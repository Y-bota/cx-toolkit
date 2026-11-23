# -*- coding: utf-8 -*-
"""超星扫码登录（纯 HTTP）：createqr -> getauthstatus/v2 轮询 -> 会话落盘。

协议来自 superstar-checker 的 qrlogin.py（2026-09 真机验证）：
  GET  /login?newversion=true    登录页拿 uuid + enc
  GET  /createqr?uuid=..&fid=-1  取二维码图片（同时激活 uuid）
  POST /getauthstatus/v2         轮询扫码状态，status:true 的 Set-Cookie 即完整会话

两步式设计（适配 MCP 工具调用超时）：
  1. qr_begin()  生成二维码 PNG + 后台线程开始轮询，立即返回图片路径
  2. qr_check()  检查轮询结果：成功 -> 会话落盘；等待中/失败 -> 状态说明

与密码登录共用同一份 cookie 持久化（config_dir/session_cookies.json），
扫码成功后其他工具直接可用。
"""

from __future__ import annotations

import re
import threading
import time
from pathlib import Path

from ..client import ChaoxingClient, AuthResult

BASE = "https://passport2.chaoxing.com"
QR_IMAGE = f"{BASE}/createqr"
POLL_STATUS = f"{BASE}/getauthstatus/v2"
LOGIN_PAGE = f"{BASE}/login?newversion=true"

POLL_INTERVAL = 3.0    # 与官方前端一致
POLLS_PER_CODE = 50    # 3s x 50 ≈ 150s 一张码寿命

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

# 状态文件（MCP 进程内跨调用共享，也用文件持久化防重启丢失）
_STATE_FILE = Path("/tmp/cx_qr_login.json")

# 进程内单例：后台轮询线程
_poll_thread: threading.Thread | None = None
_poll_lock = threading.Lock()


class ScanLoginError(Exception):
    """扫码登录可恢复错误。"""


def _load_state() -> dict:
    import json
    try:
        return json.loads(_STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_state(state: dict) -> None:
    import json
    try:
        _STATE_FILE.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def qr_begin(client: ChaoxingClient,
             qr_out: str = "/var/minis/attachments/chaoxing_qr.png") -> dict:
    """生成二维码并启动后台轮询，立即返回。

    返回 {ok, qr_path, uuid, msg}。二维码约 150 秒有效，
    用户扫码确认后调 qr_check() 拿结果。
    """
    global _poll_thread
    # 1. 登录页拿 uuid + enc
    resp = client.session.get(LOGIN_PAGE, timeout=20)
    text = resp.text
    m_uuid = re.search(r'id="uuid"\s+value="([^"]+)"', text) or \
        re.search(r'value="([^"]+)"\s+id="uuid"', text) or \
        re.search(r'"uuid"\s*:\s*"([^"]+)"', text)
    m_enc = re.search(r'id="enc"\s+value="([^"]+)"', text) or \
        re.search(r'value="([^"]+)"\s+id="enc"', text) or \
        re.search(r'"enc"\s*:\s*"([^"]+)"', text)
    if not m_uuid or not m_enc:
        raise ScanLoginError("登录页未解析到 uuid/enc（页面结构可能变化）")
    uuid, enc = m_uuid.group(1), m_enc.group(1)

    # 2. 取二维码图片（激活 uuid）
    r = client.session.get(QR_IMAGE, params={"uuid": uuid, "fid": "-1"}, timeout=20)
    if r.status_code != 200 or not r.content.startswith(PNG_SIGNATURE):
        raise ScanLoginError("二维码接口未返回有效图片，稍后重试")

    Path(qr_out).parent.mkdir(parents=True, exist_ok=True)
    Path(qr_out).write_bytes(r.content)

    # 3. 后台轮询
    _save_state({"status": "waiting", "uuid": uuid, "enc": enc,
                 "started_at": time.time(), "msg": "等待扫码"})
    with _poll_lock:
        if _poll_thread is None or not _poll_thread.is_alive():
            _poll_thread = threading.Thread(
                target=_poll_worker, args=(client, uuid, enc), daemon=True)
            _poll_thread.start()

    return {"ok": True, "qr_path": qr_out, "uuid": uuid,
            "msg": f"二维码已生成（{qr_out}），请用学习通 App 扫一扫"}


def _poll_worker(client: ChaoxingClient, uuid: str, enc: str) -> None:
    """后台轮询扫码状态（约 150 秒上限），成功后落盘会话。"""
    waited = 0
    while waited < POLLS_PER_CODE:
        try:
            r = client.session.post(
                POLL_STATUS,
                data={"enc": enc, "uuid": uuid, "doubleFactorLogin": "0",
                      "forbidotherlogin": "0"},
                headers={"X-Requested-With": "XMLHttpRequest",
                         "Referer": LOGIN_PAGE},
                timeout=20)
            if r.status_code != 200:
                time.sleep(POLL_INTERVAL)
                waited += 1
                continue
            body = r.json()
        except Exception:
            time.sleep(POLL_INTERVAL)
            waited += 1
            continue

        if body.get("status") is True:
            # 成功：Set-Cookie 即完整会话
            cookies = {c.name: c.value for c in client.session.cookies}
            if cookies.get("vc3") or cookies.get("_d"):
                client._save_cookies()
                uid = cookies.get("_uid") or cookies.get("UID") or ""
                _save_state({"status": "ok", "uid": uid,
                             "msg": "扫码登录成功，会话已保存"})
                return
        st = str(body.get("type"))
        if st == "2":
            _save_state({"status": "expired", "msg": "二维码已过期，请重新生成"})
            return
        if st in ("6", "7"):
            _save_state({"status": "cancelled",
                         "msg": "手机端取消了登录" if st == "6" else "手机端拒绝了登录"})
            return
        time.sleep(POLL_INTERVAL)
        waited += 1

    _save_state({"status": "timeout", "msg": "等待扫码超时（约 150 秒），请重新生成"})


def qr_check() -> dict:
    """检查后台扫码轮询结果。

    返回 {ok, status, msg, uid?}。ok=True 表示会话已落盘，可以直接用其他工具。
    """
    st = _load_state()
    status = st.get("status", "none")
    if status == "ok":
        return {"ok": True, "status": status, "msg": st.get("msg", "登录成功"),
                "uid": st.get("uid", "")}
    if status == "waiting":
        return {"ok": False, "status": status,
                "msg": "二维码已生成，等待手机扫码确认…"}
    return {"ok": False, "status": status, "msg": st.get("msg", "尚未开始扫码登录")}
