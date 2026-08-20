"""飞书通知模块（独立版，不依赖原项目config）"""
import os
import json
import time
import requests


_token_cache = {"token": None, "expire_at": 0}


def _get_token(app_id, app_secret):
    now = time.time()
    if _token_cache["token"] and now < _token_cache["expire_at"]:
        return _token_cache["token"]
    resp = requests.post(
        "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        json={"app_id": app_id, "app_secret": app_secret},
        timeout=10,
    )
    data = resp.json()
    if data.get("code") != 0:
        return ""
    token = data["tenant_access_token"]
    _token_cache["token"] = token
    _token_cache["expire_at"] = now + data.get("expire", 7200) - 300
    return token


def notify(title, content):
    app_id = os.getenv("FEISHU_APP_ID", "")
    app_secret = os.getenv("FEISHU_APP_SECRET", "")
    receive_id = os.getenv("FEISHU_RECEIVE_ID", "")
    receive_id_type = os.getenv("FEISHU_RECEIVE_ID_TYPE", "chat_id")

    if not app_id or not receive_id:
        print("飞书配置缺失，未发送")
        return False

    token = _get_token(app_id, app_secret)
    if not token:
        print("飞书token获取失败")
        return False

    full_text = f"{title}\n\n{content}"
    payload = {
        "receive_id": receive_id,
        "msg_type": "text",
        "content": '{"text":' + json.dumps(full_text) + '}',
    }
    resp = requests.post(
        f"https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type={receive_id_type}",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=10,
    )
    result = resp.json()
    if result.get("code") != 0:
        print(f"飞书通知失败: {result}")
        return False
    print(f"飞书通知发送成功: {title}")
    return True
