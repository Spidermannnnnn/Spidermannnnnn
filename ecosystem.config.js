module.exports = {
  apps: [
    {
      name: 'drama-api',
      cwd: 'E:/Project/ai_drama_saas/backend',
      script: 'E:/Project/ai_drama_saas/.venv/Scripts/python.exe',
      args: '-m uvicorn src.main:app --host 127.0.0.1 --port 8100',
      interpreter: 'none',
      env: { PYTHONPATH: 'E:/Project/ai_drama_saas/backend', PYTHONUNBUFFERED: '1' },
      restart_delay: 5000,
      max_restarts: 10,
      min_uptime: '10s',
      time: true
    },
    {
      name: 'drama-celery',
      cwd: 'E:/Project/ai_drama_saas/backend',
      script: 'E:/Project/ai_drama_saas/.venv/Scripts/python.exe',
      args: '-m celery -A src.core.celery_app worker -P solo -l info --without-gossip --without-mingle',
      interpreter: 'none',
      env: { PYTHONPATH: 'E:/Project/ai_drama_saas/backend', PYTHONUNBUFFERED: '1' },
      restart_delay: 5000,
      max_restarts: 10,
      time: true
    }
  ]
}
