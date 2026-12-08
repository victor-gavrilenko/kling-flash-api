import os
import time
from pathlib import Path

import requests


API_URL = "https://api-singapore.klingai.com"
API_KEY = os.getenv("KLING_API_KEY")
MODE = "check"  # "check" — без генерации; "generate" — платный запрос
PROMPT = "A cinematic aerial shot of snowy mountains at sunrise, slow camera movement."
OUTPUT_FILE = Path("kling_result.mp4")


def api_request(method, path, **kwargs):
    response = requests.request(
        method,
        f"{API_URL}{path}",
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        timeout=30,
        **kwargs,
    )
    print("Ответ Kling:", response.text)
    response.raise_for_status()
    result = response.json()
    if result.get("code") != 0:
        raise RuntimeError(f"Kling API: {result.get('message', result)}")
    return result["data"]


def main():
    if not API_KEY:
        raise RuntimeError("Не найден KLING_API_KEY в переменных окружения.")

    # Запрос списка задач проверяет доступ к API, не запускает генерацию.
    tasks = api_request("POST", "/tasks", json={"limit": 1})
    print("API доступен. Задач в ответе:", tasks.get("count", 0))

    if MODE == "check":
        print("Проверка завершена. Генерация НЕ запускалась.")
        return

    if MODE != "generate":
        raise ValueError("MODE должен быть 'check' или 'generate'.")

    payload = {
        "contents": [{"type": "prompt", "text": PROMPT}],
        "settings": {
            "resolution": "720p",
            "aspect_ratio": "16:9",
            "duration": 5,
            "audio": "native",
        },
    }

    created = api_request("POST", "/omni-video/kling-4.0-flash", json=payload)
    task_id = created["id"]
    print("Задача создана:", task_id)

    for _ in range(120):
        results = api_request("GET", "/tasks", params={"task_ids": task_id})
        if not results:
            raise RuntimeError("Kling не вернул данные запрошенной задачи.")

        task = next((item for item in results if str(item.get("id")) == str(task_id)), None)
        if task is None:
            raise RuntimeError(f"Задача {task_id} не найдена в ответе Kling.")

        status = task["status"]
        print("Статус:", status)

        if status == "failed":
            raise RuntimeError(task.get("message") or "Генерация завершилась с ошибкой")

        if status == "succeeded":
            video = next((item for item in task.get("outputs", []) if item.get("type") == "video"), None)
            if not video or not video.get("url"):
                raise RuntimeError("Задача завершена, но ссылка на видео отсутствует.")

            print("Ссылка на видео:", video["url"])
            # Ссылка может иметь ограничения на прямое скачивание (hotlink protection).
            with requests.get(video["url"], stream=True, timeout=120) as download:
                download.raise_for_status()
                with OUTPUT_FILE.open("wb") as file:
                    for chunk in download.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            file.write(chunk)
            print("Видео сохранено:", OUTPUT_FILE.resolve())
            return

        time.sleep(5)

    raise TimeoutError(f"Ожидание превышено. Задачу можно проверить позже: {task_id}")


if __name__ == "__main__":
    main()
