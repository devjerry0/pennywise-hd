def main() -> None:
    import uvicorn

    uvicorn.run("penny_hunter.app:app", host="127.0.0.1", port=8000, reload=False)
