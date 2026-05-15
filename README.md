# intel-email-resp

基于 RAG 的日文智能邮件回复服务。

这个项目的目标是：把一封日文咨询邮件解析成结构化信息，先从历史知识库里召回相似回复，再交给大模型生成一封可直接使用的客服邮件，并支持人工审核后把高质量样本回流到知识库。

## 功能

- 读取 Excel 邮件样本并导入 Chroma 向量库
- 根据用户输入生成日文客服回复
- 支持前端审核 `accept` / `reject`
- 提供 FastAPI 接口和 Streamlit 页面

## 技术方案

### 总体架构

系统分成三层：

1. 数据层：Excel 样本、Chroma 向量库、`.env` 配置
2. 服务层：邮件解析、知识召回、回复生成、accept 回流
3. 展示层：FastAPI 提供接口，Streamlit 提供交互页面

核心链路是：

`用户输入邮件 -> 结构化解析 -> 关键事件抽取 -> 相似案例召回 -> LLM 生成回复 -> 前端展示 -> accept 后回流知识库`

### 回复生成流程

1. 前端把用户输入提交到 `POST /api/v1/email/reply`
2. 后端先清理引用行，避免历史邮件内容干扰解析
3. `parse_email_text()` 从正文中提取：
   - `app_version`
   - `os_version`
   - `device_name`
   - `inquiry_type`
   - `environment`
   - `inquiry_content`
4. `EmailReplyAgent.clean_key_event()` 先把咨询内容压缩成关键事件 `key_event`
5. `retrieve_topK()` 以 `key_event` 为主查询向量库，并结合 metadata 做加权排序
6. `compose_reply()` 把用户咨询和召回知识一起交给 LLM 生成最终日文回复
7. 返回结果时，系统会把原始用户邮件逐行用 `>` 引用格式附在末尾，方便前端展示和审核

### 知识库构建流程

知识库由 `init_knowledge.py` 触发，实际执行逻辑在 `app/services/knowledge_loader.py`：

1. 读取 `data/data.xlsx`
2. 只处理首个非空行是固定客服开头语的邮件
3. 从正文里区分：
   - 正文回复 `answer`
   - 用户引用咨询 `question`
4. 如果 `question` 是“字段名: 值”的模板，则提取结构化字段
5. 如果不是模板，则把整段咨询文本直接作为 `document`

这样做的好处是，检索时既能做语义召回，也能利用结构化字段提高命中率。

### accept 回流机制

前端用户点击 `accept` 后，会调用 `POST /api/v1/email/reply/accept`。后端不会阻塞等待写入完成，而是异步把当前咨询和生成回复一起写回向量库。

回流数据的结构与知识库导入保持一致，这样新产生的高质量回复能直接参与后续召回，形成“生成 -> 审核 -> 回流 -> 再生成”的闭环。

### 组件职责

- `app/api/server.py`：FastAPI 路由、健康检查、异步任务调度
- `app/services/reply_service.py`：回复主流程编排
- `app/services/agent_service.py`：LLM 调用、召回、回复生成
- `app/services/mail_parser.py`：邮件字段解析
- `app/services/knowledge_loader.py`：Excel 到 Chroma 的导入
- `app/services/vector_store.py`：向量库与 embedding 初始化
- `streamlit_app.py`：交互页面与轮询展示

### 技术选型

- FastAPI：提供轻量、异步的后端 API
- Streamlit：快速构建人工审核界面
- LangChain：封装 Agent、ChatOpenAI 和检索式生成流程
- Chroma：本地持久化向量数据库
- HuggingFace Embeddings：生成检索向量
- OpenPyXL：读取 Excel 知识样本

## 目录

- `app/`：后端核心代码
- `data/`：Excel 知识库样本
- `chroma_data/`：本地向量库持久化目录
- `main.py`：FastAPI 入口
- `streamlit_app.py`：前端入口
- `init_knowledge.py`：初始化知识库脚本
- `run_local.sh`：本地一键启动脚本

## 环境要求

- Python 3.12+
- 建议使用 `uv`

## 安装

```bash
uv sync
```

## 环境变量

可选配置写入 `.env`：

```env
LLM_API_BASE=
LLM_API_KEY=
LLM_MODEL_NAME=
```

## 初始化知识库

```bash
python3 init_knowledge.py
```

默认会读取 `data/data.xlsx` 并写入 `chroma_data/`。

## 运行方式说明

### 后端接口

后端由 `main.py` 暴露 `app`，启动后提供以下接口：

- `GET /health`：查询当前回复任务状态
- `POST /api/v1/email/reply`：提交邮件并触发回复生成
- `POST /api/v1/email/reply/accept`：确认回复并写回知识库

`/health` 返回的状态包括：

- `idle`
- `processing`
- `success`
- `failed`

### 前端页面

`streamlit_app.py` 会轮询 `http://127.0.0.1:8000/health`，根据状态更新页面：

- `processing`：显示“思考中”
- `success`：展示生成结果
- `failed`：展示错误信息
- 结果生成后，用户可以选择 `accept` 或 `reject`

`accept` 只负责触发回流写库，不会阻塞页面。

## 启动服务

### 方式一：一键启动

```bash
bash run_local.sh
```

### 方式二：分别启动

```bash
python3 -m uvicorn main:app --host 127.0.0.1 --port 8000
python3 -m streamlit run streamlit_app.py --server.address 127.0.0.1 --server.port 8501
```

## 访问地址

- FastAPI: `http://127.0.0.1:8000`
- Health: `http://127.0.0.1:8000/health`
- Streamlit: `http://127.0.0.1:8501`

## 测试

```bash
python3 -m unittest discover -s test
```

## 配置说明

默认配置集中在 `app/core/config.py`，可通过环境变量覆盖：

- `LLM_API_BASE`
- `LLM_API_KEY`
- `LLM_MODEL_NAME`

其他默认值包括：

- `chroma_data/` 作为向量库持久化目录
- `jp_email_knowledge` 作为默认集合名
- `cl-nagoya/ruri-v3-70m` 作为 embedding 模型名

## 设计特点

- 先规则解析，再 LLM 生成，减少大模型无谓推理
- 检索前先抽取 key event，提高召回质量
- 结构化字段和自然语言正文分开存储，便于过滤和分析
- accept 回流机制让知识库可持续增长
- 后端状态机简单，前端通过轮询即可完成异步体验
