"""Windows psycopg requires a selector event loop."""
import uvicorn

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, loop="app.event_loop:selector_loop")
