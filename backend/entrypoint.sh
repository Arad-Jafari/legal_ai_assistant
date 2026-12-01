#!/bin/sh
set -e
python manage.py migrate --noinput
python manage.py seed_batax
if [ "${ENABLE_DEVELOPMENT_COUPONS}" = "true" ]; then
  python manage.py seed_batax --development
fi
python manage.py collectstatic --noinput
exec "$@"
