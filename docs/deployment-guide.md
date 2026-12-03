# 部署说明文档: 燃气轮机运行优化智能体

**版本**: 1.2
**日期**: 2026-12-03

> 1.2 按代码现状同步了环境版本（Python 3.12 / Node.js 22）、项目结构、API 清单和 v2.0 导航页面，并补充了模型管理的 LLM 配置方式和技能目录挂载。项目概览见根目录 [README.md](../README.md)，本文只讲部署。

---

## 1. 环境要求

| 项目 | 要求 |
|------|------|
| Python | 3.12。须与 Docker 镜像一致：异动检测权重是在 Python 3.12 + `xgboost 3.4.1` / `scikit-learn 1.9.1` 下重训的，版本不符有加载风险 |
| Node.js | 22 及以上（`frontend/package.json` 的 `engines` 要求） |
| 包管理器 | pip（后端），npm（前端） |
| 操作系统 | Windows / Linux |
| LLM（可选） | 任意 OpenAI 兼容端点：智谱、vLLM、Ollama 等 |

---

## 2. 项目结构

```
gas-turbine-LLM-demo-wiki-combined-with-rag/
├── backend/                    # Python 后端（FastAPI）
│   ├── requirements.txt
│   ├── .env.example            # 环境变量模板
│   ├── data/                   # 运行期数据（不入库）：SQLite、模型配置、检索索引、导入文件等
│   ├── knowledge/              # 运行期 wiki 知识库（不入库）
│   ├── skills/                 # 运行期技能目录（不入库）
│   └── src/
│       ├── api/                # 入口 main.py + routes/（19 个路由模块）
│       ├── agents/             # Agent：Chat / Analysis / RootCause / Wiki
│       ├── core/               # 调度器 + 触发引擎 + 工作流引擎
│       ├── tools/              # LangChain 工具封装（8 个）
│       ├── diagnosis/          # XGBoost 异动检测内核（含 hd1_97 权重）
│       ├── knowledge/          # wiki 管理、文档解析、混合检索
│       ├── skills/             # 技能注册与执行
│       ├── services/           # LLM 网关、模型注册表、时序查询、数据导入
│       ├── data/               # 数据连接器 + Mock 数据 + 专家规则数据
│       ├── db/                 # SQLite 模型与引擎
│       ├── auth/               # JWT 认证
│       └── config.py           # 环境变量定义
├── frontend/                   # Vue 3 前端
│   ├── package.json
│   ├── vite.config.ts          # 开发代理配置
│   └── src/
│       ├── api/                # Axios HTTP 客户端
│       ├── views/              # 功能页面（见第 9 节）
│       ├── router/             # 路由、菜单结构、角色守卫
│       ├── stores/             # 响应式状态管理
│       ├── components/         # 布局、对话面板、燃机示意图画布
│       └── types/              # TypeScript 类型定义
├── docker/                     # Compose 编排 + 前后端 Dockerfile + nginx.conf
├── knowledge/                  # 知识库规则范式（raw/ 只读 + wiki/ 五类词条）
├── docs/                       # PRD + 部署文档
├── start.bat                   # Windows 一键启动（本地开发）
└── README.md
```

---

## 3. 后端部署

### 3.1 安装依赖

```bash
cd backend
python -m venv venv
venv\Scripts\activate          # Linux / macOS: source venv/bin/activate
pip install -r requirements.txt
```

核心依赖（`backend/requirements.txt`）：
- fastapi, uvicorn, websockets, python-multipart — Web 框架和 ASGI 服务器
- langchain, langchain-openai, langchain-community, langgraph — Agent 框架、LLM 接入和工作流编排
- pandas, numpy, sqlalchemy — 数据处理和 ORM
- pydantic, pydantic-settings, python-dotenv — 配置管理
- apscheduler — 定时任务调度
- xgboost==3.4.1, scikit-learn==1.9.1 — 异动检测推理（钉版，勿随意升级）
- PyJWT, bcrypt — 登录认证
- python-docx, python-pptx, pdfplumber, openpyxl, PyYAML — 知识库文档与导入文件解析
- rank-bm25 — 知识库关键词检索

### 3.2 配置环境变量

```bash
cp .env.example .env            # Windows CMD: copy .env.example .env
```

编辑 `.env`：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `ZHIPU_API_KEY` | 占位符 | 智谱 API Key。**非空即默认走智谱**，不用智谱请留空 |
| `ZHIPU_CHAT_MODEL` | `glm-5` | 智谱对话模型 |
| `ZHIPU_EMBEDDING_MODEL` | `embedding-3` | Embedding 模型，wiki 向量检索用 |
| `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL_NAME` | 空 | 自建 OpenAI 兼容端点（vLLM / Ollama），未配智谱时生效。`LLM_BASE_URL` 留空时默认 `http://localhost:11434/v1`（Ollama） |
| `LLM_TEMPERATURE` | `0.3` | 采样温度 |
| `DATA_MODE` | `mock` | `mock` 或 `real`，决定实时监测和能效趋势的数据来源，见 7.1 |
| `DATABASE_PATH` | `data/gasturbine.db` | SQLite 路径（相对于 backend/ 目录） |
| `DATA_RETENTION_DAYS` | `365` | 时序数据保留天数（超过后自动清理） |
| `JWT_SECRET_KEY` | 占位符 | JWT 签名密钥，**生产环境务必更换为随机长字符串** |
| `JWT_EXPIRE_HOURS` | `24` | Token 有效期 |
| `ADMIN_DEFAULT_PASSWORD` | `admin123` | 首次启动时创建 admin 用户所用 |

> **LLM 是可选的。** 模型配置的取用优先级见 8.2：先看「模型管理」里的配置，没有再回退到 `.env`。LLM 初始化失败或调用失败时系统自动降级：Agent 对话返回提示，但仪表盘一键触发（能效 / 耗差 / 对标分析）和所有 API 端点照常工作。

### 3.3 启动后端

```bash
cd backend                      # 必须在 backend/ 下启动：.env 和数据库路径都相对于它
uvicorn src.api.main:app --reload --port 8000
```

验证启动成功：
```bash
curl http://localhost:8000/api/health
# 返回 {"status":"ok"}
```

交互式接口文档在 `http://localhost:8000/docs`（Swagger，无需登录）。

### 3.4 API 端点一览

写法约定：路径后括号内为支持的 HTTP 方法；`{a,b}` 表示逐项展开。路径均相对于「前缀」列。

| 前缀 | 模块 | 端点 |
|------|------|------|
| `/api/health` | 健康检查 | `/` (GET) |
| `/api/auth` | 认证 | `/login` (POST)、`/register` (POST)、`/me` (GET)、`/me/password` (PUT) |
| `/api/users` | 用户管理 | `/` (GET, POST)、`/{user_id}` (PUT, DELETE)、`/{user_id}/password` (PUT)、`/{user_id}/role` (PUT) |
| `/api/organizations` | 组织管理 | `/` (GET, POST)、`/flat` (GET)、`/{org_id}` (PUT, DELETE) |
| `/api/monitoring` | 在线监测 | `/realtime` (GET)、`/efficiency-trend` (GET)、`/mock-status` (GET)、`/mock-toggle` (POST，运行时切换 mock，重启失效) |
| `/api/analysis` | 能效智能分析 | `/efficiency` (POST)、`/loss` (POST)、`/benchmark` (POST)、`/decomposition` (POST)、`/root-cause` (POST)、`/daily-loss` (POST)、`/historical-loss` (POST)、`/qa` (POST)、`/qa/history` (GET, DELETE) |
| `/api/diagnosis` | 运行诊断 | `/datasets` (GET)、`/datasets/upload` (POST)、`/datasets/{name}` (DELETE)、`/models` (GET)、`/models/{mid}/fields` (GET)、`/analyze` (POST)、`/jobs/{job_id}` (GET)、`/latest` (GET)、`/results/{result_id}/summary` (GET)、`/results/{result_id}/series` (GET)、`/results/{result_id}/llm-analysis` (POST)、`/results/{result_id}/report` (GET) |
| `/api/warning` | 告警 | `/list` (GET)、`/center` (GET，统一告警中心)、`/{warning_id}` (GET) |
| `/api/chat` | 对话 | `/message` (POST)、`/ws` (WebSocket)、`/export-docx` (POST)、`/sessions` (GET, POST)、`/sessions/{session_id}` (GET, DELETE) |
| `/api/schedule` | 调度管理 | `/tasks` (GET, POST)、`/tasks/{task_type}` (DELETE)、`/trigger` (POST)、`/logs` (GET) |
| `/api/knowledge` | 知识库 · wiki | `/knowledge/wiki/upload` (POST)、`/knowledge/wiki/entries` (GET)、`/knowledge/wiki/entries/{entry_id}` (GET, PUT, DELETE)、`/knowledge/wiki/{categories,tags,stats,index,log,graph,raw-files}` (GET)、`/knowledge/wiki/raw-files/{filename}` (GET)、`/knowledge/wiki/{qa,rebuild-index,backfill-images}` (POST) |
| `/api/knowledge` | 知识库 · 专家规则 / 因果图 / 检维修知识 | `/knowledge/rules` (GET, POST)、`/knowledge/rules/{rule_id}` (PUT, DELETE)、`/knowledge/causal-graph` (GET)、`/knowledge/maintenance` (GET, POST) |
| `/api/knowledge` | 知识库 · 向量知识库 | `/knowledge/vector-sources` (GET, POST)、`/knowledge/vector-sources/{source_id}` (DELETE)、`/knowledge/vector-sources/{source_id}/{test,retrieve,qa}` (POST) |
| `/api/knowledge` | 知识库 · 小模型接口 / 图片 | `/models` (GET, POST)、`/models/{model_id}/health` (GET)、`/models/{model_id}/test` (POST)、`/assets/{filename}` (GET) |
| `/api/models` | 模型管理 | `/llm-models` (GET, POST)、`/llm-models/{model_id}` (PUT, DELETE)、`/llm-models/{model_id}/test` (POST)、`/llm-models-routing` (PUT)、`/ml-models` (GET, POST)、`/ml-models/{model_id}` (PUT, DELETE) |
| `/api/skills` | 技能管理 | `/` (POST)、`/list` (GET)、`/types` (GET)、`/reload` (POST)、`/import` (POST)、`/{skill_name}` (GET, PUT, DELETE)、`/{skill_name}/execute` (POST)、`/{skill_name}/references` (GET)、`/{skill_name}/export` (GET)、`/{skill_name}/files` (GET)、`/{skill_name}/files/{file_path}` (GET, PUT) |
| `/api/workflow` | 工作流 | `/` (POST)、`/list` (GET)、`/templates` (GET)、`/node-types` (GET)、`/{workflow_id}` (GET, DELETE)、`/{workflow_id}/execute` (POST) |
| `/api/data-import` | 数据导入 | `/upload` (POST)、`/jobs` (GET)、`/time-formats` (GET)、`/{job_id}` (DELETE)、`/{job_id}/execute` (POST)、`/{job_id}/status` (GET)、`/{job_id}/preview` (GET) |
| `/api/historical` | 历史分析 | `/range` (GET)、`/query` (GET)、`/stats` (GET)、`/parameters/{parameter_key}/trend` (GET) |
| `/api/data-source` | 数据源管理 | `/` (POST)、`/list` (GET)、`/{source_id}` (GET, PUT, DELETE)、`/{source_id}/test` (POST) |
| `/api/dictionary` | 数据字典 | `/parameters` (GET, POST)、`/parameters/template` (GET)、`/parameters/import` (POST)、`/parameters/export` (GET)、`/parameters/{param_id}` (PUT, DELETE)、`/baselines` (GET)、`/benchmark-indicators` (GET)、`/loss-variables` (GET, POST)、`/loss-variables/{item_id}` (PUT, DELETE)、`/waterfall-config` (GET, PUT) |
| `/api/integration` | 接口管理 | `/apis` (GET, POST)、`/apis/{api_id}` (PUT, DELETE)、`/apis/{api_id}/test` (POST)、`/logs` (GET, DELETE) |

> **认证**：除 `/api/health`、`/api/auth/login`、`/api/auth/register`、`/docs`、`/openapi.json`、`/redoc` 外，所有 `/api/*` 请求都必须在请求头携带 `Authorization: Bearer <JWT>`；WebSocket 端点通过 `?token=<JWT>` 传参。首次部署后用默认账号 `admin / admin123` 登录（**生产环境务必修改密码**，见 `PUT /api/auth/me/password`），并更换 `.env` 中的 `JWT_SECRET_KEY`。

---

## 4. 前端部署

### 4.1 安装依赖

```bash
cd frontend
npm install
```

### 4.2 开发模式启动

```bash
npm run dev
```

默认访问 `http://localhost:5173`，Vite 自动代理 `/api` 请求到后端 `http://localhost:8000`。

代理配置在 `frontend/vite.config.ts`：
```typescript
proxy: {
  '/api': {
    target: 'http://localhost:8000',
    changeOrigin: true,
  },
}
```

如果后端使用其他端口，修改 `target` 即可。

### 4.3 生产构建

```bash
npm run build
```

先跑 `vue-tsc` 类型检查再打包，输出到 `frontend/dist/`，可部署到 Nginx 等 Web 服务器。

Nginx 配置示例：
```nginx
server {
    listen 80;
    server_name your-domain;

    # 允许大文件上传（数据字典 xlsx / 时序数据 / 知识库文档）
    client_max_body_size 100m;
    # 数据问答等含 LLM 调用的请求较慢，放宽代理读超时
    proxy_read_timeout 300s;

    root /path/to/gas-turbine-LLM-demo-wiki-combined-with-rag/frontend/dist;
    index index.html;

    # SPA 路由回退
    location / {
        try_files $uri $uri/ /index.html;
    }

    # API 代理到后端
    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
    }
}
```

---

## 5. Docker 部署（推荐）

适用于快速部署和容器化生产环境。项目已内置完整的 Docker 配置，一条命令即可启动前后端。

### 5.1 前置条件

| 项目 | 要求 |
|------|------|
| Docker | 20.10+ |
| Docker Compose | v2（docker compose 命令） |
| 磁盘空间 | ≥ 2 GB（镜像构建） |

### 5.2 目录结构

```
docker/
├── docker-compose.yml        # 编排文件
├── backend/
│   └── Dockerfile            # 后端镜像（Python 3.12-slim + pip，依赖经阿里云镜像源安装）
└── frontend/
    ├── Dockerfile            # 前端镜像（Node 22 构建 + Nginx 运行，依赖经 npmmirror 安装）
    └── nginx.conf            # Nginx 反向代理配置
```

### 5.3 架构说明

| 容器 | 基础镜像 | 功能 | 端口映射 |
|------|----------|------|----------|
| `gas-turbine-backend` | python:3.12-slim | FastAPI 后端服务 | `8000:8000` |
| `gas-turbine-frontend` | nginx:alpine | 前端静态资源 + API 反向代理 | `18081:80` |

前端容器内的 Nginx 通过 Docker 网络（`gas-app-network`）将 `/api/` 请求代理到 `backend:8000`，外部只需访问前端端口即可。

> **只能用 compose 启动**，不要手动 `docker run` 单独拉容器。手动启动的容器不在这张网络里，前端 Nginx 解析不到 `backend`，会报 `host not found in upstream "backend"` 并反复重启。

后端镜像只打包 `backend/src`（含异动检测权重）；`data`、`knowledge`、`skills` 和 `.env` 由宿主机挂载，见 5.6。

### 5.4 快速启动

**1）准备环境变量**

```bash
# 在项目根目录下，确保后端 .env 文件存在
cp backend/.env.example backend/.env
# 根据需要编辑 ZHIPU_API_KEY / LLM_BASE_URL 等配置
```

> **注意**：这一步不能省。compose 把 `backend/.env` 当作文件挂载，文件不存在时该路径会变成目录，后端读不到配置。

> **注意**：Docker 环境中如果 LLM 服务在宿主机运行，`LLM_BASE_URL` 不能使用 `localhost`，需使用 `host.docker.internal`（Docker Desktop）或宿主机 IP。端口也不要用 8000，它已经映射给后端容器自己。

```ini
# Windows / macOS (Docker Desktop)
LLM_BASE_URL=http://host.docker.internal:11434/v1    # 例：Ollama

# Linux（使用宿主机实际 IP，如 192.168.1.100）
LLM_BASE_URL=http://192.168.1.100:11434/v1
```

使用智谱等公网 API 时无需以上处理，填入 `ZHIPU_API_KEY` 即可（容器需能访问外网）。

**2）构建并启动**

```bash
# 在项目根目录执行
docker compose -f docker/docker-compose.yml up -d --build
```

首次执行会构建镜像，耗时约 2-5 分钟（取决于网络速度）。

**3）验证**

```bash
# 检查容器状态
docker compose -f docker/docker-compose.yml ps

# 健康检查
curl http://localhost:8000/api/health
# 返回 {"status":"ok"}
```

浏览器访问 `http://localhost:18081` 即可使用系统。

### 5.5 常用操作

```bash
# 查看日志
docker compose -f docker/docker-compose.yml logs -f

# 仅查看后端日志
docker compose -f docker/docker-compose.yml logs -f backend

# 重启服务
docker compose -f docker/docker-compose.yml restart

# 停止并删除容器
docker compose -f docker/docker-compose.yml down

# 停止并删除容器 + 镜像
docker compose -f docker/docker-compose.yml down --rmi all
```

### 5.6 数据持久化

docker-compose.yml 通过 volumes 挂载以下目录，内容在容器重建后不会丢失：

| 宿主机路径 | 容器内路径 | 说明 |
|------------|------------|------|
| `backend/data` | `/app/data` | SQLite 数据库、LLM 与算法模型配置、对话会话、检索索引、导入的时序文件、运行诊断的数据集与报告、接口管理配置与日志 |
| `backend/knowledge` | `/app/knowledge` | wiki 知识库（原始资料、词条、图片） |
| `backend/skills` | `/app/skills` | 技能（界面创建或导入的技能及其文件） |
| `backend/.env` | `/app/.env` | 环境变量配置 |

> **数据库**：`backend/data/gasturbine.db`（SQLite，WAL 模式）存储全部业务数据——时序数据（`tsd_time_series`）、参数字典、数据问答历史（`tsd_historical_qa_messages`，按用户隔离）、用户/组织等。表结构在容器启动时由 `init_db()` 自动创建并做在线迁移（如补 `user_id` 列），**无需手动建表**。

> **不会持久的内容**：定时任务配置、执行日志和工作流目前是内存存储，后端重启即丢失，与是否挂载无关。

### 5.7 自定义端口

如需修改对外端口，编辑 `docker/docker-compose.yml` 中的 `ports` 映射：

```yaml
# 后端端口（默认 8000）
ports:
  - "9000:8000"    # 将宿主机 9000 映射到容器 8000

# 前端端口（默认 18081）
ports:
  - "80:80"        # 将宿主机 80 映射到容器 80
```

改后端的宿主机端口不影响前端容器：它在容器网络内始终访问 `backend:8000`。

---

## 6. 常见问题

### Q: 端口 8000 被占用
```bash
# Windows: 查看占用进程
netstat -ano | findstr ":8000"
# 结束进程
taskkill /PID <PID> /F

# 或换端口启动
uvicorn src.api.main:app --reload --port 8001
# 同时修改 frontend/vite.config.ts 中的 proxy target
```

vLLM 的默认端口也是 8000，本地模型请换一个端口启动（见 8.1）。

### Q: 对话提示 LLM 不可用或调用失败
LLM 不影响系统运行。`BaseAgent` 在初始化失败或调用失败时都不会中断服务，此时：
- 仪表盘一键触发分析 → 正常（工具直调）
- Agent 对话功能 → 提示「LLM 服务暂不可用」或「LLM 调用失败」
- 所有 REST API → 正常

注意端点不可达通常在启动时不报错，到对话时才失败。排查顺序：
1. 用了「模型管理」：确认对话场景配置了可用模型，端点和 Key 正确（用「联通测试」验证）；改完配置后重启后端（见 8.2）。
2. 没用「模型管理」：检查 `.env`。`ZHIPU_API_KEY` 若还是模板占位符，会被当作已配置智谱而调用失败，不用智谱就留空；或确认 `LLM_BASE_URL` 可达。
3. Docker 环境：`LLM_BASE_URL` 不能写 `localhost`，改 `host.docker.internal` 或宿主机 IP。

### Q: 前端页面数据全部显示 0
确认后端已启动且前端代理配置正确：
1. 后端终端应显示 `Uvicorn running on http://127.0.0.1:8000`
2. 浏览器访问 `http://localhost:8000/api/health` 应返回 `{"status":"ok"}`
3. 如果后端端口不是 8000，需要同步修改 `frontend/vite.config.ts`

### Q: pip install 报错
确认 Python 版本是 3.12：
```bash
python --version
```
版本过旧装不上钉版的 xgboost；版本过新（如 3.14）时部分依赖没有预编译 wheel，会转而源码编译并在 Windows 上失败。

### Q: npm install 或 npm run dev 报错
确保 Node.js 版本不低于 22：
```bash
node --version
```

### Q: 耗差分析结果为空或提示「无 coalLossValue」
耗差分析依赖导入数据中的 `{因素}_coalLossValue` / `_optimalLossValue` 时序项（见 7.2）。确认上传的时序文件包含这些字段，且 parameter_key 命名与 `LOSS_HIERARCHY` 的因素名一致（如 `压气机效率_coalLossValue`）。因素缺值会自动跳过，不影响其他因素。

### Q: 数据问答报「timeout exceeded」
数据问答需执行耗差分析 + 知识库检索 + LLM 生成，耗时较长（前端已设 180s 超时）。若仍超时：①确认 LLM 服务可达（排查方式同上）；②大数据量时段耗差分析较慢，缩小查询时段；③nginx `proxy_read_timeout` 已设 300s，无需改动。

### Q: 前端容器反复重启，日志报 `host not found in upstream "backend"`
没用 compose 启动，或后端容器不在 compose 网络里（例如网络被删过后又单独 `docker start` 过容器）。在项目根目录重建：
```bash
docker compose -f docker/docker-compose.yml up -d --force-recreate
```

---

## 7. 数据来源与耗差分析数据契约

### 7.1 数据来源

系统通过 SQLite（`backend/data/gasturbine.db`）持久化时序数据，经「扩展功能 → 数据导入」页面或 `/api/data-import/upload` 上传 xlsx/csv 导入；导入后即可驱动历史分析、耗差分析、数据问答等功能。

各功能的数据来源：

- **实时监测、能效趋势**：由 `DATA_MODE` 决定。`real` 从 SQLite 取最新时序，库内无数据时自动回退 mock；`mock` 使用模拟数据。可在运行时用 `POST /api/monitoring/mock-toggle` 临时切换，重启后失效。实现集中在 `backend/src/data/connector.py`。
- **耗差分析**（实时 / 每日 / 历史耗差、偏差分解）：直接读取导入数据中**系统上报的已算好耗差值**做偏差分解，**不使用 mock**。
- **能效分析、对标分析**：目前恒为 mock（`connector.get_efficiency_analysis` / `get_benchmark_analysis` 尚未接真实数据源）。接入时修改 connector 实现，上层代码无需变动。
- **运行诊断**：数据集模式读取上传的 xlsx，实时数据模式从时序库取数，见 7.3。

运行期文件都在 `backend/` 下，备份或迁移时按此清单：

| 路径 | 内容 |
|------|------|
| `data/gasturbine.db` | SQLite 数据库（时序、字典、问答历史、用户等） |
| `data/uploads/` | 数据导入的上传文件 |
| `data/chat_sessions/` | 对话会话 |
| `data/chunk_store/` | wiki 检索索引 |
| `data/expert_rules.json` | 专家规则 |
| `data/llm_models.json`、`data/ml_models.json` | LLM 模型配置与场景路由、算法模型注册表 |
| `data/integration_apis.json`、`data/integration_logs.json` | 接口管理的接口资源与调用日志 |
| `data/diagnosis/` | 运行诊断的演示数据集（`demo_data/`，只读）、上传数据集（`uploads/`）、分析报告（`reports/`） |
| `knowledge/` | wiki 知识库（`raw/` 原始资料与图片、`wiki/` 词条） |
| `skills/` | 技能目录 |

### 7.2 耗差分析数据契约（部署关键）

耗差分析（`loss_analysis_tool`）沿「能耗偏差 → 燃机效率 / 余热锅炉效率 / 汽机效率 → 各下属因素」层级做偏差分解，依赖时序表中按命名约定上报的耗差值：

| 时序 parameter_key 后缀 | 含义 |
|------|------|
| `{name}_coalLossValue` | 对标基准耗差 (g/kWh) — 评估模式「对标基准」 |
| `{name}_optimalLossValue` | 对标最优耗差 (g/kWh) — 评估模式「对标最优」 |
| `{name}_value` | 运行过程值 |
| `{name}_referValue` | 基准参考值 |

其中 `{name}` ∈ {`能耗偏差`（总量）, `燃机效率`/`余热锅炉效率`/`汽机效率`（3 子系统）, 各因素}，因素归属见 `LOSS_HIERARCHY`（`backend/src/tools/loss_analysis_tool.py`）。

- **评估模式**：`coal`（对标基准，用 coalLossValue）/ `optimal`（对标最优，用 optimalLossValue），全程用对应值，二者不混用
- **聚合方式**（实时页）：`raw`=最新单点、`1d`=最近1天均值、`1w`=最近1周均值
- **负荷率三区间**（可选）：若时序含「负荷率」或「发电机有功功率」参数，自动按 <10% 舍去、10–60% 关注异常偏高、>60% 详细分析；无则整体分析
- 因素缺某模式的值时自动跳过（容错，不 mock）

### 7.3 运行诊断数据与模型

- **数据来源二选一**：数据集模式读取 `backend/data/diagnosis/` 下的 xlsx（`demo_data/` 为演示数据，只读、不可删除；`uploads/` 为页面上传）；实时数据模式从时序库按机组和时间范围取数。两者进入同一套推理流程。
- **模型文件**：每个算法一个目录 `backend/src/diagnosis/models/<模型ID>/`，内含配置 `<模型ID>.json` 和权重 `data/model_files/<时间戳>/model_weights.pkl`。当前内置 `hd1_97`，随代码和镜像分发，无需额外下载。
- **权重版本敏感**：权重是 pickle 文件，依赖 Python 3.12 + `xgboost 3.4.1` / `scikit-learn 1.9.1`，本地与镜像必须保持同版本。训练离线进行（入口 `backend/src/diagnosis/train.py`），系统只负责推理。
- **判定口径**：预测值落在分位区间外且 |实际值 − 预测值| > 4 记为异常；异常点连续成段（间隔 ≤5 个采样点合并，段长 ≥3），再按活跃告警的测点组合切分事件窗。

---

## 8. LLM 接入指南

LLM 通过 OpenAI 兼容接口接入，可以接智谱等公网 API，也可以接 vLLM / Ollama 起的本地模型。系统按以下优先级取配置：

1. **「模型管理」里登记的模型**（推荐）：支持多个端点，可设默认模型并按场景路由，持久化在 `backend/data/llm_models.json`。
2. **`.env` 单模型配置**：「模型管理」里没有可用模型时生效。`ZHIPU_API_KEY` 非空走智谱，否则走 `LLM_BASE_URL`。

### 8.1 接入本地模型

使用 vLLM 或 Ollama 启动 OpenAI 兼容接口：

```bash
# vLLM 方式（端口避开 8000，它已留给后端）
python -m vllm.entrypoints.openai.api_server --model Qwen/Qwen2.5-72B-Instruct --port 8080

# Ollama 方式
ollama serve
ollama run qwen2.5:72b
```

### 8.2 配置连接

**方式一：模型管理界面**

用 admin 登录，进入「模型与技能管理 → 模型管理」：
1. 新增模型，填写名称、端点（OpenAI 兼容）、模型 ID、API Key，可调超时、max_tokens 和思考模式开关。
2. 点「联通测试」确认端点可达：后端发一条极简消息，返回非空回复才算通过（最长等待 60 秒）。
3. 设为默认模型，或按场景（对话 / 根因诊断 / 知识库生成 / 分析问答）分别指定模型。

界面里登记的 Key 只做掩码回显；重新保存时需要粘贴完整 Key 才会更新。

> **生效时机**：异动根因分析等每次请求新建连接的功能保存后立即生效；Agent 对话的模型实例在后端启动时创建，改完配置后重启后端最稳妥。

**方式二：`.env` 回退**

编辑 `backend/.env`：
```ini
# 本地开发
LLM_BASE_URL=http://localhost:8080/v1    # vLLM
# 或
LLM_BASE_URL=http://localhost:11434/v1   # Ollama

LLM_API_KEY=empty
LLM_MODEL_NAME=Qwen2.5-72B-Instruct
```

Docker 环境把 `localhost` 换成 `host.docker.internal` 或宿主机 IP（见 5.4）。同时把 `ZHIPU_API_KEY` 留空，否则会优先走智谱。修改 `.env` 后重启后端生效。

---

## 9. 功能页面清单

导航为两级结构（左侧一级菜单 + 顶部二级菜单）。标 † 的菜单仅 `admin` 角色可见，路由守卫会按角色拦截。

| 一级菜单 | 二级页面 | 路由 | 页面文件 | 功能说明 |
|----------|----------|------|----------|----------|
| 登录 | — | `/login` | Login.vue | JWT 登录 |
| 首页 | — | `/` | HomePage.vue | 状态卡片 + 燃机示意图 + 快捷操作 + 预警/日志 |
| 在线监测 | 全局 | `/monitor/global` | EfficiencyMonitor.vue | SCADA 组态图 + 效率指标 + 趋势图 |
| 在线监测 | 压气机 / 燃烧室 / 透平 / 发电机 / 辅机 | `/monitor/{compressor,combustion,turbine,generator,auxiliary}` | ComponentMonitor.vue | 部件效率指标 + 测点实时值网格 + 多测点趋势（同一页面按部件参数复用） |
| 能效智能分析 | 实时耗差分析 | `/energy/realtime` | LossAnalysis.vue | 损失柱状图 + 瀑布图 + 明细表 |
| 能效智能分析 | 每日耗差 | `/energy/daily` | DailyLossAnalysis.vue | 按日聚合的耗差报告 |
| 能效智能分析 | 历史耗差 | `/energy/history` | HistoryLossAnalysis.vue | 按时间段查询历史耗差 |
| 能效智能分析 | 耗差根因分析 | `/energy/root-cause` | RootCauseDiagnosis.vue | 因果图 + 候选根因 + 证据链 + 诊断结论 |
| 运行诊断 | 运行监督 | `/diagnosis/supervision` | OperationSupervision.vue | XGBoost 推理曲线 + 事件分组告警 |
| 运行诊断 | 告警详情 | `/diagnosis/warning` | WarningManagement.vue | 预警列表与详情、异动事件 |
| 运行诊断 | 异动根因分析 | `/diagnosis/anomaly-root-cause` | AnomalyRootCause.vue | LLM 综合根因分析、报告导出 |
| 健康评估 | — | `/health` | PlaceholderPage.vue | 占位，功能建设中 |
| 调度管理 | — | `/schedule` | ScheduleManagement.vue | 定时任务配置与执行历史 |
| 知识库 | wiki 知识库 / 向量知识库 / 因果图 | `/knowledge/{wiki,vector,causal}` | ModelKnowledge.vue | 词条管理、文档入库、知识图谱、向量库接入、专家规则、因果图（按分区参数复用） |
| 模型与技能管理 † | 模型管理 | `/models/manage` | ModelManagement.vue | LLM 多模型接入、场景路由、算法模型注册表 |
| 模型与技能管理 † | 技能管理 | `/models/skills` | SkillManagement.vue | 技能增删改、导入导出、执行 |
| 模型与技能管理 † | 工作流 | `/models/workflow` | WorkflowEditor.vue | LangGraph 工作流可视化编排 |
| 扩展功能 † | 数据导入 | `/extensions/data-import` | DataImport.vue | 时序数据 xlsx / csv 导入 |
| 扩展功能 † | 数据字典 | `/extensions/dictionary` | DataDictionary.vue | 监测参数 + 基准值模型 + 对标指标 + 耗差变量 |
| 扩展功能 † | 历史分析 | `/extensions/historical` | HistoricalData.vue | 多参数时序查询、统计、历史耗差 |
| 扩展功能 † | 接口管理 | `/extensions/api-management` | InterfaceManagement.vue | 第三方接口资源管理、在线调试、调用日志 |
| 系统管理 † | 用户管理 | `/system/users` | UserManagement.vue | 用户与角色 |
| 系统管理 † | 组织管理 | `/system/organizations` | OrganizationManagement.vue | 组织管理 |

v1 的扁平菜单路径（如 `/efficiency`、`/loss`、`/warning`）仍保留，会自动重定向到对应的新路径。

---

*本文档随系统迭代持续更新。*
