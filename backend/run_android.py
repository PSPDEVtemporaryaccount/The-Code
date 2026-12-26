"""One-tap launcher for THE CODE backend on Android/Pydroid 3.

Open this file in Pydroid 3 and press Run. Keep Pydroid open while using
the dashboard; Android may pause background apps.
"""
import uvicorn

if __name__ == "__main__":
    print("\nTHE CODE démarre sur http://127.0.0.1:8000/")
    print("Garde Pydroid ouvert pendant l'utilisation. Ctrl+C pour arrêter.\n")
    uvicorn.run(
        "app:app",
        host="127.0.0.1",
        port=8000,
        reload=False,
        log_level="info",
    )
