"""Gemini API adapter for automated code review experiments."""

import json
import os
import time
import requests

from pathlib import Path
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from dotenv import dotenv_values


project_path = Path(__file__).resolve().parent

output_path = project_path / "outputs"
output_path.mkdir(parents=True, exist_ok=True)

config = dotenv_values(project_path / ".env")

gemini_api_key = config.get("GEMINI_API_KEY")

if not gemini_api_key:
    raise RuntimeError("Gemini API key is not configured")

review_model = "gemini-3.5-flash-lite"
evaluation_model = "gemini-3.1-flash-lite"

api_log_path = output_path / "api_request_log.jsonl"
quota_path = output_path / "api_quota_tracker.json"

api_log_path.touch(exist_ok=True)

model_limits = {
    review_model: {
        "requests_per_minute": 12,
        "requests_per_day": 450
    },
    evaluation_model: {
        "requests_per_minute": 12,
        "requests_per_day": 450
    }
}

retry_status_codes = {500, 502, 503, 504}

retry_errors = {
    "API request timed out",
    "API connection error"
}


def load_quota_tracker():

    if quota_path.exists():

        with quota_path.open(
            "r", encoding="utf-8"
        ) as file:

            return json.load(file)

    return {
        model: []
        for model in model_limits
    }


def save_quota_tracker(tracker):

    temporary_path = quota_path.with_suffix(".tmp")

    with temporary_path.open(
        "w", encoding="utf-8"
    ) as file:

        json.dump(tracker, file, indent=4)

        file.flush()
        os.fsync(file.fileno())

    os.replace(temporary_path, quota_path)


def get_recent_requests(model, tracker):

    cutoff = (
        datetime.now(timezone.utc)
        - timedelta(hours=24)
    )

    recent_requests = []

    for timestamp in tracker.get(model, []):

        request_time = datetime.fromisoformat(timestamp)

        if request_time >= cutoff:

            recent_requests.append(timestamp)

    return recent_requests


def wait_for_request(model):

    if model not in model_limits:

        raise ValueError("Model is not configured")

    tracker = load_quota_tracker()

    recent_requests = get_recent_requests(
        model, tracker
    )

    daily_limit = model_limits[model][
        "requests_per_day"
    ]

    if len(recent_requests) >= daily_limit:

        return False

    minimum_interval = (
        60 / model_limits[model]["requests_per_minute"]
    )

    if recent_requests:

        last_request = datetime.fromisoformat(
            max(recent_requests)
        )

        elapsed = (
            datetime.now(timezone.utc) - last_request
        ).total_seconds()

        waiting_time = minimum_interval - elapsed

        if waiting_time > 0:

            time.sleep(waiting_time)

    return True


def register_request(model):

    tracker = load_quota_tracker()

    recent_requests = get_recent_requests(
        model, tracker
    )

    if len(recent_requests) >= model_limits[model][
        "requests_per_day"
    ]:

        raise RuntimeError("Local quota exhausted")

    recent_requests.append(
        datetime.now(timezone.utc).isoformat()
    )

    tracker[model] = recent_requests

    save_quota_tracker(tracker)


def call_gemini(
    prompt,
    model,
    temperature=0.2,
    max_tokens=2048,
    response_schema=None
):

    url = (
        "https://generativelanguage.googleapis.com/"
        "v1beta/models/" + model + ":generateContent"
    )

    headers = {
        "x-goog-api-key": gemini_api_key,
        "Content-Type": "application/json"
    }

    generation_config = {
        "temperature": temperature,
        "maxOutputTokens": max_tokens
    }

    if response_schema is not None:

        generation_config["responseMimeType"] = (
            "application/json"
        )

        generation_config["responseSchema"] = (
            response_schema
        )

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt}
                ]
            }
        ],
        "generationConfig": generation_config
    }

    result = {
        "model": model,
        "model_version": None,
        "success": False,
        "status_code": None,
        "response": None,
        "input_tokens": None,
        "output_tokens": None,
        "thinking_tokens": None,
        "total_tokens": None,
        "response_time": None,
        "finish_reason": None,
        "error": None
    }

    start_time = time.perf_counter()

    try:

        response = requests.post(
            url,
            headers=headers,
            json=payload,
            timeout=120
        )

        result["status_code"] = response.status_code

        if response.status_code != 200:

            result["error"] = (
                "HTTP error " + str(response.status_code)
            )

            return result

        data = response.json()

        # Record the provider-reported model version
        result["model_version"] = data.get("modelVersion")

        usage = data.get("usageMetadata", {})

        result["input_tokens"] = usage.get(
            "promptTokenCount"
        )

        result["output_tokens"] = usage.get(
            "candidatesTokenCount"
        )

        result["thinking_tokens"] = usage.get(
            "thoughtsTokenCount", 0
        )

        result["total_tokens"] = usage.get(
            "totalTokenCount"
        )

        candidates = data.get("candidates", [])

        if not candidates:

            result["error"] = "No response candidate returned"

            return result

        candidate = candidates[0]

        parts = candidate.get(
            "content", {}
        ).get("parts", [])

        response_text = "\n".join(
            part.get("text", "")
            for part in parts
            if not part.get("thought", False)
        )

        result["response"] = response_text

        result["finish_reason"] = candidate.get(
            "finishReason"
        )

        if (
            response_text.strip()
            and result["finish_reason"] == "STOP"
        ):

            result["success"] = True

        else:

            result["error"] = "Incomplete or empty response"

    except requests.exceptions.JSONDecodeError:

        result["error"] = "Invalid API response"

    except requests.exceptions.Timeout:

        result["error"] = "API request timed out"

    except requests.exceptions.RequestException:

        result["error"] = "API connection error"

    except ValueError:

        result["error"] = "Invalid API response"

    finally:

        result["response_time"] = round(
            time.perf_counter() - start_time, 3
        )

    return result


def call_gemini_with_retry(
    prompt,
    model,
    temperature=0.2,
    max_tokens=2048,
    response_schema=None,
    max_attempts=3
):

    if max_attempts < 1:
        raise ValueError("At least one attempt is required")

    attempt_history = []
    start_time = time.perf_counter()

    for attempt in range(1, max_attempts + 1):

        # Check the local request allowance
        if not wait_for_request(model):

            return {
                "model": model,
                "success": False,
                "response": None,
                "status_code": None,
                "error": "Local daily request allowance reached",
                "attempts": len(attempt_history),
                "attempt_history": attempt_history,
                "total_elapsed_time": round(
                    time.perf_counter() - start_time, 3
                )
            }

        # Count every attempted API request
        register_request(model)

        result = call_gemini(
            prompt=prompt,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            response_schema=response_schema
        )

        # Record each attempt
        attempt_history.append({
            "attempt": attempt,
            "success": result["success"],
            "status_code": result["status_code"],
            "response_time": result["response_time"],
            "input_tokens": result["input_tokens"],
            "output_tokens": result["output_tokens"],
            "total_tokens": result["total_tokens"],
            "error": result["error"]
        })

        # Stop when a successful response is received
        if result["success"]:
            break

        status_code = result["status_code"]
        error = result["error"]

        # Do not repeatedly request an exhausted quota
        if status_code == 429:
            break

        # Check whether the failure is temporary
        retryable = (
            status_code in retry_status_codes
            or error in retry_errors
        )

        if not retryable:
            break

        # Wait before the next attempt
        if attempt < max_attempts:

            waiting_time = 5 * (2 ** (attempt - 1))

            print(
                "Temporary API failure. Retrying in",
                waiting_time,
                "seconds."
            )

            time.sleep(waiting_time)

    # Add execution history to the final result
    result["attempts"] = len(attempt_history)
    result["attempt_history"] = attempt_history

    result["total_elapsed_time"] = round(
        time.perf_counter() - start_time, 3
    )

    return result


def log_api_result(
    result,
    stage,
    instance_id=None,
    strategy=None
):

    log_record = {
        "request_id": str(uuid4()),

        "timestamp_utc": datetime.now(
            timezone.utc
        ).isoformat(),

        "stage": stage,
        "instance_id": instance_id,
        "strategy": strategy,

        "model": result.get("model"),
        "model_version": result.get("model_version"),

        "success": result.get("success"),
        "status_code": result.get("status_code"),

        "input_tokens": result.get("input_tokens"),
        "output_tokens": result.get("output_tokens"),
        "thinking_tokens": result.get("thinking_tokens"),
        "total_tokens": result.get("total_tokens"),

        "response_time": result.get("response_time"),

        "total_elapsed_time": result.get(
            "total_elapsed_time"
        ),

        "finish_reason": result.get("finish_reason"),
        "attempts": result.get("attempts", 1),

        "attempt_history": result.get(
            "attempt_history", []
        ),

        "error": result.get("error")
    }

    # Append one JSON record without overwriting old data
    with api_log_path.open(
        "a", encoding="utf-8"
    ) as file:

        file.write(json.dumps(log_record) + "\n")

    return log_record


def read_api_logs():

    records = []

    with api_log_path.open(
        "r", encoding="utf-8"
    ) as file:

        for line in file:

            if line.strip():

                records.append(json.loads(line))

    return records
