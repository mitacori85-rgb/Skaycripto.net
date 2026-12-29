"""Railway injects PORT; local Docker falls back to 8000."""
import os,uvicorn
if __name__=="__main__":
    if os.getenv("SKAY_STARTUP_TESTS") == "1":
        from startup_check import run
        run()
    uvicorn.run("api:create_app",factory=True,host="0.0.0.0",port=int(os.getenv("PORT","8000")),
                access_log=False,timeout_keep_alive=5,limit_concurrency=40)
