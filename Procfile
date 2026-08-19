web: gunicorn core.wsgi:application --log-file -
worker: celery -A core worker -l info
