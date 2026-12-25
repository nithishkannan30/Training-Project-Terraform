import os

import psycopg
import redis

queue = redis.Redis.from_url(os.environ["REDIS_URL"], socket_timeout=None)  # wait for jobs without timing out
print("worker waiting for jobs", flush=True)
while True:
    _, raw = queue.brpop("reviews")
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        db.execute("UPDATE reviews SET status='IN_PROGRESS' WHERE id=%s", (int(raw),))
    print(f"picked review {int(raw)}", flush=True)  # Module 2 adds the scans here
