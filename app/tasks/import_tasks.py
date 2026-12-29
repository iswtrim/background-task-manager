import logging
import shutil
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from app.celery_app import celery_app
from app.core.storage import ARTIFACTS_DIR, UPLOADS_DIR
from app.db.worker_session import worker_session_maker
from app.models import ImportArtifact, ImportTask
from app.services.csv_processor import CSVInputError, process_csv_file

logger = logging.getLogger(__name__)


def mark_import_failed(task_id: UUID, message: str) -> None:
    with worker_session_maker() as session:
        import_task = session.get(ImportTask, task_id)

        if import_task is None:
            return

        import_task.status = 'failed'
        import_task.error_message = message
        import_task.finished_at = datetime.now(UTC)

        session.commit()


@celery_app.task(name='app.tasks.import_tasks.prepare_import')
def prepare_import(task_id: str) -> None:
    import_task_id = UUID(task_id)

    # Получаем задачу и исходный файл из PostgreSQL.
    with worker_session_maker() as session:
        import_task = session.get(ImportTask, import_task_id)

        if import_task is None:
            logger.warning('Import task not found: %s', task_id)
            return

        if import_task.status != 'pending':
            logger.info(
                'Skipping import task %s: current status is %s',
                task_id,
                import_task.status,
            )
            return

        uploaded_file = import_task.uploaded_file

        if uploaded_file is None:
            import_task.status = 'failed'
            import_task.error_message = 'Uploaded file metadata not found.'
            import_task.finished_at = datetime.now(UTC)
            session.commit()
            return

        storage_key = uploaded_file.storage_key
        options = dict(import_task.options)

        import_task.status = 'running'
        import_task.started_at = datetime.now(UTC)
        import_task.error_message = None

        session.commit()

    # Проверяем путь к исходному CSV.
    uploads_root = UPLOADS_DIR.resolve()
    input_path = (uploads_root / storage_key).resolve()

    if input_path.parent != uploads_root:
        mark_import_failed(
            import_task_id,
            'Invalid uploaded file storage key.',
        )
        logger.error('Invalid storage key for task %s', task_id)
        return

    if not input_path.is_file():
        mark_import_failed(
            import_task_id,
            'Uploaded file not found in storage.',
        )
        logger.error('Uploaded file not found for task %s', task_id)
        return

    # Определяем пути для выходных CSV.
    task_artifacts_dir = ARTIFACTS_DIR / str(import_task_id)

    normalized_path = task_artifacts_dir / 'normalized.csv'
    errors_path = task_artifacts_dir / 'errors.csv'

    try:
        # Выполняем обработку CSV.
        result = process_csv_file(
            input_path=input_path,
            normalized_path=normalized_path,
            errors_path=errors_path,
            options=options,
        )

    except CSVInputError as exc:
        # Ошибка пользовательского файла: задача завершается со статусом failed.
        shutil.rmtree(task_artifacts_dir, ignore_errors=True)

        mark_import_failed(import_task_id, str(exc))

        logger.warning(
            'CSV validation failed for task %s: %s',
            task_id,
            exc,
        )
        return

    except Exception:
        # Неожиданная техническая ошибка.
        shutil.rmtree(task_artifacts_dir, ignore_errors=True)

        logger.exception(
            'Unexpected error while processing import task %s',
            task_id,
        )

        mark_import_failed(
            import_task_id,
            'Unexpected error while processing the CSV file.',
        )

        raise

    # Регистрируем выходные файлы в PostgreSQL и завершаем бизнес-задачу.
    try:
        with worker_session_maker() as session:
            import_task = session.get(ImportTask, import_task_id)

            if import_task is None:
                raise RuntimeError(
                    f'Import task {task_id} disappeared during processing.'
                )

            artifacts_dir_key = Path('artifacts') / str(import_task_id)

            normalized_storage_key = (
                    artifacts_dir_key / 'normalized.csv'
            ).as_posix()

            errors_storage_key = (
                    artifacts_dir_key / 'errors.csv'
            ).as_posix()

            normalized_artifact = ImportArtifact(
                artifact_type='normalized_csv',
                filename='normalized.csv',
                storage_key=normalized_storage_key,
                size_bytes=normalized_path.stat().st_size,
                import_task_id=import_task_id,
            )

            errors_artifact = ImportArtifact(
                artifact_type='errors_csv',
                filename='errors.csv',
                storage_key=errors_storage_key,
                size_bytes=errors_path.stat().st_size,
                import_task_id=import_task_id,
            )

            session.add_all([
                normalized_artifact,
                errors_artifact,
            ])

            import_task.total_rows = result.total_rows
            import_task.processed_rows = result.total_rows

            import_task.result_summary = {
                'total_rows': result.total_rows,
                'valid_rows': result.valid_rows,
                'error_rows': result.error_rows,
            }

            import_task.status = (
                'completed'
                if result.error_rows == 0
                else 'completed_with_errors'
            )

            import_task.finished_at = datetime.now(UTC)

            session.commit()

    except Exception:
        shutil.rmtree(task_artifacts_dir, ignore_errors=True)

        logger.exception(
            'Failed to save import results for task %s',
            task_id,
        )

        mark_import_failed(
            import_task_id,
            'Failed to save import results.',
        )

        raise

    logger.info(
        'Import task %s completed: total_rows=%s, valid_rows=%s, error_rows=%s',
        task_id,
        result.total_rows,
        result.valid_rows,
        result.error_rows,
    )
