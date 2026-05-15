import time

import requests
import streamlit as st


API_BASE_URL = "http://127.0.0.1:8000"


st.set_page_config(page_title="智能邮件回复服务", page_icon="📧", layout="centered")

st.title("智能邮件回复服务")

# 使用 session_state 保存表单状态和轮询结果，避免页面刷新后丢失。
if "is_submitted" not in st.session_state:
    st.session_state.is_submitted = False
if "reply_result" not in st.session_state:
    st.session_state.reply_result = ""
if "status_message" not in st.session_state:
    st.session_state.status_message = ""
if "submitted_email_text" not in st.session_state:
    st.session_state.submitted_email_text = ""
if "review_choice" not in st.session_state:
    st.session_state.review_choice = ""


with st.form("email_reply_form"):
    user_input = st.text_area("请输入咨询内容", height=220, placeholder="请在这里输入需要生成回复的邮件内容")
    submitted = st.form_submit_button("提交")

    if submitted:
        if not user_input.strip():
            st.warning("请输入咨询内容后再提交。")
        else:
            try:
                # 提交咨询内容到后端接口，触发后台回复任务。
                response = requests.post(
                    f"{API_BASE_URL}/api/v1/email/reply",
                    json={"email_text": user_input},
                    timeout=10,
                )
                response.raise_for_status()
                st.session_state.is_submitted = True
                st.session_state.reply_result = ""
                # 这里不再写入“思考中”，避免和轮询区域的提示重复显示。
                st.session_state.status_message = ""
                st.session_state.submitted_email_text = user_input
                st.session_state.review_choice = ""
            except requests.RequestException as exc:
                st.session_state.is_submitted = False
                st.session_state.status_message = f"提交失败：{exc}"


if st.session_state.status_message:
    st.info(st.session_state.status_message)


if st.session_state.is_submitted:
    placeholder = st.empty()

    # 每两秒轮询一次健康检查接口，直到任务成功返回结果。
    while True:
        try:
            health_response = requests.get(f"{API_BASE_URL}/health", timeout=500)
            health_response.raise_for_status()
            health_data = health_response.json()
        except requests.RequestException as exc:
            placeholder.error(f"状态查询失败：{exc}")
            break

        status = health_data.get("status", "idle")
        result = health_data.get("result", "")
        message = health_data.get("message", "")

        if status == "success":
            st.session_state.reply_result = result
            st.session_state.status_message = ""
            st.session_state.is_submitted = False
            placeholder.success("回复内容已生成")
            break

        if status == "failed":
            st.session_state.status_message = f"生成失败：{message or '未知错误'}"
            st.session_state.is_submitted = False
            placeholder.error(st.session_state.status_message)
            break

        placeholder.info("思考中")
        time.sleep(2)


if st.session_state.reply_result:
    st.subheader("回复内容")
    st.text_area("生成结果", value=st.session_state.reply_result, height=320)
    st.caption("本次回复是否接受")

    buttons_disabled = bool(st.session_state.review_choice)
    reject_col, accept_col = st.columns(2)

    with reject_col:
        if st.button("reject", use_container_width=True, disabled=buttons_disabled):
            # reject 不触发后端操作，只记录用户选择并将按钮置灰。
            st.session_state.review_choice = "reject"
            st.rerun()

    with accept_col:
        if st.button("accept", use_container_width=True, disabled=buttons_disabled):
            try:
                # accept 只做一次轻量触发，后端异步入库，前端不感知处理进度。
                response = requests.post(
                    f"{API_BASE_URL}/api/v1/email/reply/accept",
                    json={
                        "inquiry_text": st.session_state.submitted_email_text,
                        "reply_text": st.session_state.reply_result,
                    },
                    timeout=10,
                )
                response.raise_for_status()
                st.session_state.review_choice = "accept"
                st.rerun()
            except requests.RequestException as exc:
                st.warning(f"接受操作提交失败：{exc}")

    if st.session_state.review_choice == "reject":
        st.info("已选择 reject")
    elif st.session_state.review_choice == "accept":
        st.success("已选择 accept")
