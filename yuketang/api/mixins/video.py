from __future__ import annotations

import math
import random
import time
import uuid
from typing import Any, Callable

from ...core.constants import BASE_URL, VIDEO_HEARTBEAT_URL, VIDEO_WATCH_PROGRESS_URL
from ...core.http import ensure_success_payload
from ...models import VideoHeartbeatEvent


class VideoWatchMixin:
    def get_video_watch_progress(
        self,
        *,
        course_id: int,
        user_id: int,
        classroom_id: int,
        video_id: int,
    ) -> dict[str, Any]:
        data = self._request_json(
            "GET",
            VIDEO_WATCH_PROGRESS_URL,
            params={
                "cid": course_id,
                "user_id": user_id,
                "classroom_id": classroom_id,
                "video_type": "video",
                "vtype": "rate",
                "video_id": video_id,
                "snapshot": 1,
            },
            referer=f"{BASE_URL}/v2/web/xcloud/video-student/{classroom_id}/{video_id}?hide_return=1",
        )
        video_progress = data.get("data", {}).get(str(video_id))
        return video_progress if isinstance(video_progress, dict) else {}

    def post_video_heartbeat(
        self,
        *,
        classroom_id: int,
        leaf_id: int,
        university_id: int,
        platform_id: int,
        heart_data: list[VideoHeartbeatEvent | dict[str, Any]],
    ) -> dict[str, Any]:
        self.apply_learning_context(university_id, platform_id, classroom_id=classroom_id)
        payload = [
            item.to_payload()
            if isinstance(item, VideoHeartbeatEvent)
            else VideoHeartbeatEvent.model_validate(item).to_payload()
            for item in heart_data
        ]
        response = self.session.post(
            VIDEO_HEARTBEAT_URL,
            json={"heart_data": payload},
            headers={
                "Origin": BASE_URL,
                "Referer": (
                    f"{BASE_URL}/v2/web/xcloud/video-student/{classroom_id}/{leaf_id}"
                    "?hide_return=1"
                ),
            },
            timeout=20,
        )
        response.raise_for_status()
        if not response.text.strip():
            return {}
        return ensure_success_payload(response.json())

    def simulate_video_watch(
        self,
        *,
        classroom_id: int,
        leaf_id: int,
        university_id: int,
        platform_id: int,
        course_id: int,
        user_id: int,
        sku_id: int,
        ccid: str,
        duration: float,
        target_rate: float = 1.0,
        heartbeat_interval: int = 5,
        batch_size: int = 1,
        max_seconds: float | None = None,
        playback_rate: float = 2.0,
        sleep_jitter: float = 0.3,
        emit: Callable[[str], None] | None = None,
        progress_callback: Callable[[float, float], None] | None = None,
        heartbeat_callback: Callable[[int, float, float], None] | None = None,
    ) -> dict[str, Any]:
        """模拟一次视频观看会话，并将服务端进度推进到目标区间。

        核心流程：
        1. 读取已有观看进度并计算 target_point。
        2. 发送 loadeddata/play 起始事件。
        3. 以 heartbeat_interval 递增 current_point，按 batch_size 分批上报心跳。
        4. 发送 pause/videoend 收尾事件，再次读取进度并返回前后对比。

        该方法通过 playback_rate 与 sleep_jitter 控制本地等待时间，
        在不改变业务参数的前提下模拟更自然的播放节奏。
        """
        # 参数保护：尽早拦截无效配置，避免发送异常心跳数据。
        if duration <= 0:
            raise ValueError("视频时长必须大于 0。")
        if not 0 < target_rate <= 1:
            raise ValueError("target_rate 必须在 (0, 1] 范围内。")
        if heartbeat_interval <= 0:
            raise ValueError("heartbeat_interval 必须大于 0。")
        if batch_size <= 0:
            raise ValueError("batch_size 必须大于 0。")
        if playback_rate <= 0:
            raise ValueError("playback_rate 必须大于 0。")
        if sleep_jitter < 0:
            raise ValueError("sleep_jitter 不能小于 0。")

        # 读取当前观看进度，计算本次模拟希望推进到的目标秒数。
        progress_before = self.get_video_watch_progress(
            course_id=course_id,
            user_id=user_id,
            classroom_id=classroom_id,
            video_id=leaf_id,
        )
        start_point = float(progress_before.get("last_point") or 0.0)
        start_rate = float(progress_before.get("rate") or 0.0)
        target_point = float(math.ceil(duration * target_rate))
        if max_seconds is not None:
            target_point = min(target_point, start_point + max_seconds)
        target_point = min(float(duration), target_point)

        # 已达到目标进度时直接返回，避免重复上报。
        if start_point >= target_point:
            return {
                "leaf_id": leaf_id,
                "classroom_id": classroom_id,
                "before": progress_before,
                "after": progress_before,
                "sent_events": 0,
                "target_point": round(target_point, 1),
                "watched_seconds": 0.0,
            }

        # page_id + sequence 用于模拟同一播放会话中的连续事件流。
        page_id = f"{leaf_id}_{uuid.uuid4().hex[:8]}"
        current_point = start_point
        sequence = 0
        heart_data: list[VideoHeartbeatEvent] = []
        pending_heart_data: list[VideoHeartbeatEvent] = []
        posted_batches = 0

        def add_event(event_type: str, point: float, *, from_point: float = 0.0, to_point: float = 0.0) -> None:
            # 构造单条心跳事件，并放入待提交队列。
            nonlocal sequence
            sequence += 1
            event = VideoHeartbeatEvent(
                interval_seconds=max(5, heartbeat_interval),
                event_type=event_type,
                platform="web",
                provider="cc",
                business="ykt",
                current_point=round(point, 1),
                from_point=round(from_point, 1) if event_type == "seeking" else 0,
                to_point=round(to_point, 1) if event_type == "seeking" else 0,
                playback_rate=playback_rate,
                timestamp_ms=str(int(time.time() * 1000)),
                user_id=user_id,
                course_id=course_id,
                leaf_id=leaf_id,
                cc_id=ccid,
                duration=round(duration, 1),
                page_id=page_id,
                sequence=sequence,
                content_type="video",
                user_ip="",
                sku_id=str(sku_id),
                classroom_id=str(classroom_id),
                cards_id=0,
                slide=0,
                video_url="",
            )
            heart_data.append(event)
            pending_heart_data.append(event)

        def flush_pending(force: bool = False) -> None:
            # 按 batch_size 分批上报，force=True 用于首尾强制提交。
            nonlocal posted_batches
            if not pending_heart_data:
                return
            if not force and len(pending_heart_data) < batch_size:
                return
            self.post_video_heartbeat(
                classroom_id=classroom_id,
                leaf_id=leaf_id,
                university_id=university_id,
                platform_id=platform_id,
                heart_data=pending_heart_data.copy(),
            )
            posted_batches += 1
            if heartbeat_callback:
                heartbeat_callback(len(heart_data), current_point, target_point)
            if emit:
                emit(
                    f"leaf={leaf_id} 已提交 {len(heart_data)} 条心跳，"
                    f"当前进度 {current_point:.1f}/{target_point:.1f}"
                )
            pending_heart_data.clear()

        # 先发送进入播放态事件，再进入 heartbeat 循环推进进度。
        add_event("loadeddata", current_point)
        add_event("play", current_point)
        flush_pending(force=True)
        if progress_callback:
            progress_callback(current_point, target_point)
        while current_point < target_point:
            next_point = min(target_point, current_point + heartbeat_interval)
            # 按播放倍速换算真实等待时间，并加入轻微抖动模拟自然播放。
            time.sleep(
                max(
                    0.0,
                    (next_point - current_point) / playback_rate
                    + random.uniform(-sleep_jitter, sleep_jitter),
                )
            )
            current_point = next_point
            add_event("heartbeat", current_point)
            flush_pending()
            if progress_callback:
                progress_callback(current_point, target_point)

        # 结束时补发收尾事件，保证服务端看到完整状态转移。
        add_event("videoend" if target_point >= duration else "pause", current_point)
        flush_pending(force=True)

        # 再次拉取进度，返回本次模拟前后对比结果。
        progress_after = self.get_video_watch_progress(
            course_id=course_id,
            user_id=user_id,
            classroom_id=classroom_id,
            video_id=leaf_id,
        )
        return {
            "leaf_id": leaf_id,
            "classroom_id": classroom_id,
            "before": progress_before,
            "after": progress_after,
            "sent_events": len(heart_data),
            "posted_batches": posted_batches,
            "target_point": round(target_point, 1),
            "watched_seconds": round(max(0.0, current_point - start_point), 1),
            "start_rate": start_rate,
            "end_rate": float(progress_after.get("rate") or 0.0),
        }


__all__ = ["VideoWatchMixin"]
