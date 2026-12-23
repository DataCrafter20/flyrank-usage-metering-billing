import argparse
import logging
import time

from app.db.session import SessionLocal
from app.workers.worker_service import BackgroundJobWorker


def main():
    parser = argparse.ArgumentParser(description="FlyRank background worker")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Process at most one available job and exit.",
    )
    parser.add_argument(
        "--poll-interval",
        type=int,
        default=5,
        help="Seconds between checks when running continuously.",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    while True:
        db = SessionLocal()
        try:
            processed = BackgroundJobWorker.process_one(db)
        finally:
            db.close()

        if args.once:
            break

        if not processed:
            time.sleep(max(args.poll_interval, 1))


if __name__ == "__main__":
    main()
