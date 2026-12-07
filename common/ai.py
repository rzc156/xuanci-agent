# -*- coding: utf-8 -*-
"""OpenAI 兼容接口的流式客户端（标准库 urllib 实现）。"""
from __future__ import annotations

import base64
import json
import socket
import time
import urllib.error
import urllib.request


class ApiError(Exception):
    pass


class Cancelled(Exception):
    pass


def _endpoint(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return base + "/chat/completions"


def _headers(api_key: str) -> dict:
    return {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        "Authorization": "Bearer " + api_key,
        "User-Agent": "XuanCiAgent/1.0",
    }


def _friendly_http_error(exc: urllib.error.HTTPError) -> str:
    detail = ""
    try:
        raw = exc.read().decode("utf-8", "replace")
        try:
            obj = json.loads(raw)
            err = obj.get("error")
            if isinstance(err, dict):
                detail = err.get("message") or err.get("code") or ""
            elif isinstance(err, str):
                detail = err
            detail = detail or obj.get("message") or ""
        except Exception:
            detail = raw[:300]
    except Exception:
        pass
    detail = (detail or "").strip().replace("\n", " ")
    mapping = {
        400: "请求被拒绝（400）",
        401: "鉴权失败（401），请检查 API Key",
        403: "没有访问权限（403）",
        404: "接口地址或模型名不存在（404）",
        429: "请求太频繁或额度不足（429）",
        500: "模型服务内部错误（500）",
        502: "模型服务网关错误（502）",
        503: "模型服务暂不可用（503）",
    }
    head = mapping.get(exc.code, f"请求失败（HTTP {exc.code}）")
    return head + ("：" + detail[:300] if detail else "")


def stream_chat(api: dict, messages: list[dict], on_delta, cancel,
                on_reason=None, timeout: float = 300.0, max_tokens: int = 6000) -> dict:
    """阻塞式流式请求，逐段回调 on_delta(str)。返回汇总信息。"""
    payload = {
        "model": api["model"],
        "messages": messages,
        "stream": True,
        "max_tokens": max_tokens,
    }
    req = urllib.request.Request(
        _endpoint(api["base_url"]),
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=_headers(api["api_key"]),
        method="POST",
    )
    content_parts: list[str] = []
    reasoning_parts: list[str] = []
    finish_reason = None
    started = time.time()

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            for raw in resp:
                if cancel.is_set():
                    raise Cancelled()
                line = raw.decode("utf-8", "replace").strip()
                if not line or line.startswith(":") or not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    obj = json.loads(data)
                except Exception:
                    continue
                choices = obj.get("choices") or []
                if not choices:
                    continue
                choice = choices[0] or {}
                delta = choice.get("delta") or {}
                piece = delta.get("content")
                if isinstance(piece, str) and piece:
                    content_parts.append(piece)
                    on_delta(piece)
                reason = delta.get("reasoning_content") or delta.get("reasoning")
                if isinstance(reason, str) and reason:
                    reasoning_parts.append(reason)
                    if on_reason:
                        on_reason(reason)
                if choice.get("finish_reason"):
                    finish_reason = choice["finish_reason"]
    except urllib.error.HTTPError as exc:
        raise ApiError(_friendly_http_error(exc)) from None
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, socket.timeout) or isinstance(exc, TimeoutError):
            raise ApiError("请求超时，模型服务没有及时响应。可以稍后重试，或在设置里换个模型。") from None
        raise ApiError(f"网络连接失败：{reason}") from None
    except (socket.timeout, TimeoutError):
        raise ApiError("请求超时，模型服务没有及时响应。可以稍后重试，或在设置里换个模型。") from None
    except OSError as exc:
        raise ApiError(f"网络连接中断：{exc}") from None

    text = "".join(content_parts)
    if not text.strip() and not reasoning_parts:
        raise ApiError("模型没有返回内容，请重试或在设置里换个模型。")
    return {
        "content": text,
        "reasoning": "".join(reasoning_parts),
        "finish_reason": finish_reason,
        "elapsed": time.time() - started,
    }


def _image_endpoint(base_url: str) -> str:
    base = (base_url or "").rstrip("/")
    for suffix in ("/chat/completions", "/completions"):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
            break
    if base.endswith("/images/generations"):
        return base
    return base + "/images/generations"


def _image_ext(data: bytes) -> str:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:2] == b"\xff\xd8":
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return "png"


def generate_image(api: dict, prompt: str, model: str = "", size: str = "1024x1024",
                   timeout: float = 180.0) -> dict:
    """调用 OpenAI 兼容的 /images/generations，返回 {data, ext, model, url}。"""
    prompt = (prompt or "").strip()
    if not prompt:
        raise ApiError("图片描述是空的，无法生成。")
    payload = {"prompt": prompt, "n": 1}
    if model:
        payload["model"] = model
    if size:
        payload["size"] = size
    req = urllib.request.Request(
        _image_endpoint(api["base_url"]),
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={**_headers(api["api_key"]), "Accept": "application/json"},
        method="POST",
    )
    started = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = _friendly_http_error(exc)
        if "404" in detail or "not found" in detail.lower():
            raise ApiError(
                "这个接口没有提供图片生成能力（/images/generations 不可用）。"
                "请在设置里换一个支持图片生成的模型或服务。") from None
        raise ApiError(detail) from None
    except urllib.error.URLError as exc:
        raise ApiError(f"网络连接失败：{getattr(exc, 'reason', exc)}") from None
    except (socket.timeout, TimeoutError):
        raise ApiError("生成图片超时了，可以稍后重试或换一个模型。") from None
    except OSError as exc:
        raise ApiError(f"网络连接中断：{exc}") from None

    try:
        obj = json.loads(body)
    except Exception:
        raise ApiError(f"图片接口返回了无法识别的内容：{body[:200]}") from None
    data = obj.get("data")
    item = {}
    if isinstance(data, list) and data:
        item = data[0] if isinstance(data[0], dict) else {}
    elif isinstance(obj, dict):
        item = obj
    b64 = (item.get("b64_json") or item.get("b64") or item.get("image_base64")
           or obj.get("b64_json"))
    url = item.get("url") or obj.get("url")
    raw = b""
    if isinstance(b64, str) and b64.strip():
        b64 = b64.strip()
        if b64.startswith("data:") and "," in b64:
            b64 = b64.split(",", 1)[1]
        try:
            raw = base64.b64decode(b64)
        except Exception:
            raise ApiError("图片接口返回的 base64 数据损坏。") from None
    elif isinstance(url, str) and url.startswith(("http://", "https://")):
        try:
            dl = urllib.request.Request(url, headers={
                "User-Agent": "XuanCiAgent/1.0",
                "Accept": "image/*,*/*",
            })
            with urllib.request.urlopen(dl, timeout=timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            raise ApiError(f"下载生成的图片失败（HTTP {exc.code}）。") from None
        except urllib.error.URLError as exc:
            raise ApiError(f"下载生成的图片失败：{getattr(exc, 'reason', exc)}") from None
        except (socket.timeout, TimeoutError):
            raise ApiError("下载生成的图片超时了。") from None
    if not raw:
        err = ""
        if isinstance(obj.get("error"), dict):
            err = obj["error"].get("message") or obj["error"].get("code") or ""
        elif isinstance(obj.get("message"), str):
            err = obj["message"]
        raise ApiError("图片接口没有返回图片数据。" + (f"（{err[:200]}）" if err else ""))
    return {
        "data": raw,
        "ext": _image_ext(raw),
        "model": model,
        "url": url or "",
        "elapsed": time.time() - started,
    }


def test_connection(api: dict, timeout: float = 30.0) -> dict:
    """小请求验证接口是否可用，返回 {ok, latency, text} 或抛出 ApiError。"""
    payload = {
        "model": api["model"],
        "messages": [{"role": "user", "content": "回复：ok"}],
        "stream": False,
        "max_tokens": 8,
    }
    req = urllib.request.Request(
        _endpoint(api["base_url"]),
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={**_headers(api["api_key"]), "Accept": "application/json"},
        method="POST",
    )
    started = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        raise ApiError(_friendly_http_error(exc)) from None
    except urllib.error.URLError as exc:
        raise ApiError(f"网络连接失败：{getattr(exc, 'reason', exc)}") from None
    except (socket.timeout, TimeoutError):
        raise ApiError("连接超时。") from None
    latency = time.time() - started
    try:
        obj = json.loads(body)
        choices = obj.get("choices") or []
        text = ""
        if choices:
            text = (choices[0].get("message") or {}).get("content") or ""
        return {"ok": True, "latency": latency, "text": text.strip()[:80]}
    except Exception:
        return {"ok": True, "latency": latency, "text": body[:80]}
