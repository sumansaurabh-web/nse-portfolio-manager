import time
from datetime import datetime
from apscheduler.schedulers.blocking import BlockingScheduler
from main import run_portfolio_job  # Import your pipeline runner from main.py

def scheduled_job():
    print(f"\n[APScheduler] Job triggered at: {datetime.now()}")
    try:
        run_portfolio_job()
    except Exception as e:
        print(f"[APScheduler Error] Job failed with exception: {e}")

if __name__ == "__main__":
    scheduler = BlockingScheduler()
    
    # SCHEDULE OPTION 1: Run every day at 4:00 PM (Market close)
    scheduler.add_job(
        scheduled_job, 
        'cron', 
        hour=16, 
        minute=00, 
        timezone='Asia/Kolkata'
    )
    
    # SCHEDULE OPTION 2: For testing purposes right now (uncomment to test every 2 minutes)
    #scheduler.add_job(scheduled_job, 'interval', minutes=2)

    print("=== Autonomous Portfolio Scheduler Initialized ===")
    print("Waiting for scheduled trigger time (Daily at 4:00 PM IST)... Press Ctrl+C to exit.")
    
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        print("\nScheduler shut down gracefully.")