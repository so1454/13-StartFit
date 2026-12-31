import time

from django.db import IntegrityError, OperationalError, transaction


def toggle_unique_relation(model, *, max_attempts=6, **lookup) -> bool:
    """Atomically toggle a unique-together relation safely under SQLite concurrency."""
    for attempt in range(max_attempts):
        try:
            with transaction.atomic():
                obj, created = model.objects.get_or_create(**lookup)
                if created:
                    return True
                obj.delete()
                return False
        except IntegrityError:
            if attempt == max_attempts - 1:
                raise
        except OperationalError as exc:
            msg = str(exc).lower()
            if ("locked" in msg or "busy" in msg) and attempt < max_attempts - 1:
                time.sleep(0.02 * (attempt + 1))
                continue
            raise
    return False
