from __future__ import annotations

import requests
from typing import Callable

from ..models import AudioVideoPlayurlData, Mp4Box


DEFAULT_TIMEOUT = 20
DEFAULT_HEAD_BYTES = 512 * 1024
DEFAULT_TAIL_BYTES = 2 * 1024 * 1024
DEFAULT_FULL_DOWNLOAD_LIMIT = 64 * 1024 * 1024


def _emit_debug(debug: Callable[[str], None] | None, message: str) -> None:
    if debug is not None:
        debug(message)


def _parse_box_header(
    data: bytes,
    offset: int,
    *,
    require_complete: bool = True,
) -> Mp4Box | None:
    if offset < 0 or offset + 8 > len(data):
        return None

    size = int.from_bytes(data[offset : offset + 4], "big")
    box_type = data[offset + 4 : offset + 8]
    header_size = 8

    if size == 1:
        if offset + 16 > len(data):
            return None
        size = int.from_bytes(data[offset + 8 : offset + 16], "big")
        header_size = 16
    elif size == 0:
        size = len(data) - offset

    if size < header_size:
        return None
    if require_complete and offset + size > len(data):
        return None

    return Mp4Box(
        start=offset,
        size=size,
        header_size=header_size,
        box_type=box_type,
    )


def _find_box_by_scan(
    data: bytes,
    box_type: bytes,
    *,
    start: int = 0,
    end: int | None = None,
    require_complete: bool = True,
) -> Mp4Box | None:
    limit = len(data) if end is None else min(end, len(data))
    cursor = start
    while cursor < limit:
        match = data.find(box_type, cursor, limit)
        if match < 0:
            return None
        header = _parse_box_header(
            data,
            match - 4,
            require_complete=require_complete,
        )
        if header and header.box_type == box_type:
            return header
        cursor = match + 1
    return None


def _parse_mvhd_duration(data: bytes) -> float | None:
    if len(data) < 20:
        return None

    version = data[0]
    if version == 0:
        timescale = int.from_bytes(data[12:16], "big")
        duration = int.from_bytes(data[16:20], "big")
    elif version == 1:
        if len(data) < 32:
            return None
        timescale = int.from_bytes(data[20:24], "big")
        duration = int.from_bytes(data[24:32], "big")
    else:
        return None

    if timescale <= 0 or duration <= 0:
        return None
    return duration / timescale


def _extract_mp4_duration(data: bytes) -> float | None:
    moov_box = _find_box_by_scan(data, b"moov")
    if moov_box is None:
        return None

    mvhd_box = _find_box_by_scan(
        data,
        b"mvhd",
        start=moov_box.payload_start,
        end=moov_box.end,
    )
    if mvhd_box is None:
        return None

    return _parse_mvhd_duration(data[mvhd_box.payload_start : mvhd_box.end])


def _extract_total_size(response: requests.Response, body: bytes) -> int | None:
    content_range = response.headers.get("Content-Range", "")
    if "/" in content_range:
        total_text = content_range.rsplit("/", 1)[-1].strip()
        if total_text.isdigit():
            return int(total_text)

    content_length = response.headers.get("Content-Length", "")
    if content_length.isdigit():
        if response.status_code == 206:
            return None
        return max(int(content_length), len(body))

    return len(body) if body else None


def _read_bytes(
    url: str,
    *,
    session: requests.Session,
    timeout: int,
    headers: dict[str, str] | None,
    range_header: str | None = None,
    debug: Callable[[str], None] | None = None,
    stage: str = "read",
) -> tuple[bytes, int | None]:
    request_headers = dict(headers or {})
    if range_header:
        request_headers["Range"] = range_header
    response = session.get(url, headers=request_headers, timeout=timeout)
    response.raise_for_status()
    body = response.content
    total_size = _extract_total_size(response, body)
    _emit_debug(
        debug,
        (
            f"{stage}: status={response.status_code}, "
            f"requested_range={range_header or 'full'}, "
            f"bytes={len(body)}, total_size={total_size}, "
            f"content_range={response.headers.get('Content-Range') or '-'}, "
            f"content_length={response.headers.get('Content-Length') or '-'}"
        ),
    )
    return body, total_size


def _expand_head_to_cover_moov(
    url: str,
    *,
    session: requests.Session,
    timeout: int,
    headers: dict[str, str] | None,
    head_data: bytes,
    total_size: int | None,
    debug: Callable[[str], None] | None = None,
) -> tuple[bytes, int | None]:
    moov_box = _find_box_by_scan(
        head_data,
        b"moov",
        require_complete=False,
    )
    if moov_box is None:
        _emit_debug(debug, "head-expand: moov header not found in head window")
        return head_data, total_size

    if moov_box.end <= len(head_data):
        _emit_debug(
            debug,
            (
                f"head-expand: moov already complete in head window, "
                f"size={moov_box.size}, head_bytes={len(head_data)}"
            ),
        )
        return head_data, total_size

    request_end = moov_box.end - 1
    if total_size is not None:
        request_end = min(request_end, total_size - 1)

    if request_end < len(head_data):
        _emit_debug(
            debug,
            (
                f"head-expand: skipped because request_end={request_end} "
                f"is within current_head={len(head_data)}"
            ),
        )
        return head_data, total_size

    expanded_head_bytes = request_end + 1
    _emit_debug(
        debug,
        (
            f"head-expand: incomplete moov detected, start={moov_box.start}, "
            f"size={moov_box.size}, current_head={len(head_data)}, "
            f"expanded_head={expanded_head_bytes}"
        ),
    )
    expanded_head_data, expanded_total_size = _read_bytes(
        url,
        session=session,
        timeout=timeout,
        headers=headers,
        range_header=f"bytes=0-{request_end}",
        debug=debug,
        stage="head-expand",
    )
    return expanded_head_data, expanded_total_size or total_size


def pick_preferred_video_url(playurl_data: AudioVideoPlayurlData) -> str:
    return playurl_data.playurl.sources.get('quality10')[0]


def get_video_duration(
    url: str,
    *,
    session: requests.Session | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    headers: dict[str, str] | None = None,
    head_bytes: int = DEFAULT_HEAD_BYTES,
    tail_bytes: int = DEFAULT_TAIL_BYTES,
    full_download_limit: int = DEFAULT_FULL_DOWNLOAD_LIMIT,
    debug: Callable[[str], None] | None = None,
) -> float | None:
    client = session or requests.Session()
    _emit_debug(
        debug,
        (
            f"start: url={url.split('?', 1)[0]}, head_bytes={head_bytes}, "
            f"tail_bytes={tail_bytes}, full_download_limit={full_download_limit}"
        ),
    )

    head_data, total_size = _read_bytes(
        url,
        session=client,
        timeout=timeout,
        headers=headers,
        range_header=f"bytes=0-{max(0, head_bytes - 1)}",
        debug=debug,
        stage="head",
    )
    duration = _extract_mp4_duration(head_data)
    _emit_debug(
        debug,
        f"head: moov_found={_find_box_by_scan(head_data, b'moov') is not None}, duration={duration!r}",
    )
    if duration:
        return duration

    expanded_head_data, total_size = _expand_head_to_cover_moov(
        url,
        session=client,
        timeout=timeout,
        headers=headers,
        head_data=head_data,
        total_size=total_size,
        debug=debug,
    )
    if expanded_head_data != head_data:
        head_data = expanded_head_data
        duration = _extract_mp4_duration(head_data)
        _emit_debug(
            debug,
            (
                f"head-expand: moov_found={_find_box_by_scan(head_data, b'moov') is not None}, "
                f"duration={duration!r}"
            ),
        )
        if duration:
            return duration

    if total_size and total_size > len(head_data):
        tail_start = max(0, total_size - tail_bytes)
        _emit_debug(debug, f"tail: request_start={tail_start}, request_end={total_size - 1}")
        tail_data, _ = _read_bytes(
            url,
            session=client,
            timeout=timeout,
            headers=headers,
            range_header=f"bytes={tail_start}-{total_size - 1}",
            debug=debug,
            stage="tail",
        )
        duration = _extract_mp4_duration(tail_data)
        _emit_debug(
            debug,
            f"tail: moov_found={_find_box_by_scan(tail_data, b'moov') is not None}, duration={duration!r}",
        )
        if duration:
            return duration

        if total_size <= full_download_limit:
            full_data, _ = _read_bytes(
                url,
                session=client,
                timeout=timeout,
                headers=headers,
                debug=debug,
                stage="full",
            )
            duration = _extract_mp4_duration(full_data)
            _emit_debug(
                debug,
                f"full: moov_found={_find_box_by_scan(full_data, b'moov') is not None}, duration={duration!r}",
            )
            if duration:
                return duration
        else:
            _emit_debug(
                debug,
                f"full: skipped because total_size={total_size} exceeds limit={full_download_limit}",
            )
    else:
        if total_size is None:
            _emit_debug(debug, "tail/full: skipped because total_size is unknown")
        else:
            _emit_debug(
                debug,
                f"tail/full: skipped because total_size={total_size} <= head_bytes={len(head_data)}",
            )

    _emit_debug(debug, "result: duration=None")
    return None


__all__ = ["get_video_duration", "pick_preferred_video_url"]
