# 燃气轮机运行优化智能体

面向燃气轮机机组的智能运维系统。它把电厂已有的分析小模型（能效分析、耗差分析、机组对标）和 XGBoost 异动检测封装成可调度的 Agent，用「仪表盘 + 对话」混合界面把**监测 → 分析 → 诊断**收敛到一套系统里，并内置文件驱动的技术知识库（上传文档 → 自动提取知识 → 生成 wiki 词条 → 知识图谱）。

- **当前阶段**：Demo（单机组、3–5 人并发）。PRD Phase 1–4 已完成，健康评估为占位页，规模化升级（Phase 6）待方案定稿。
- **安全边界**：只做分析与建议，不下发控制指令；默认本地部署，公网大模型须经显式配置才启用。

## 功能地图

导航为两级结构（左侧一级菜单 + 顶部二级菜单），共 10 个一级菜单：

| 一级菜单 | 二级页面 | 说明 |
|---|---|---|
| 首页 | — | 运行状态总览、燃机机组示意图、快捷分析入口（能效 / 耗差 / 对标 / 综合优化）、最近预警与执行日志 |
| 在线监测 | 全局 · 压气机 · 燃烧室 · 透平 · 发电机 · 辅机 | SCADA 组态图与效率指标（当前值 / 设计值 / 偏差率）；各部件测点实时值、正常范围、超限标注、多测点趋势 |
| 能效智能分析 | 实时耗差分析 · 每日耗差 · 历史耗差 · 耗差根因分析 | 耗差柱状图 / 瀑布图 / 明细与趋势；根因分析含因果图、候选根因排序、证据链、LLM 诊断结论 |
| 运行诊断 | 运行监督 · 告警详情 · 异动根因分析 | XGBoost 残差异动检测（实际 / 预测 / 残差曲线，告警按事件分组）；事件告警；LLM 综合根因分析（规则匹配 + 知识库 + 事件窗数据），可导出 Markdown 报告 |
| 健康评估 | — | 占位，规划中 |
| 调度管理 | — | 定时任务配置、启停、执行历史 |
| 知识库 | wiki 知识库 · 向量知识库 · 因果图 | wiki 词条管理与文档入库、知识图谱；外部向量知识库接入与联通测试；专家规则、因果图编辑 |
| 模型与技能管理 † | 模型管理 · 技能管理 · 工作流 | LLM 多模型接入与场景路由、算法模型注册表；技能管理；LangGraph 工作流可视化编排 |
| 扩展功能 † | 数据导入 · 数据字典 · 历史分析 · 接口管理 | 时序数据导入；参数 / 基准值 / 对标指标 / 耗差变量配置；多参数时序查询与统计；第三方接口资源管理与在线调试 |
| 系统管理 † | 用户管理 · 组织管理 | 用户与角色、组织 |

† 仅 `admin` 角色可见。

跨菜单能力：右侧可折叠对话面板（多轮对话、结果回填仪表盘、导出 Markdown / Word）、一键与定时触发的分析调度、右上角统一告警中心（聚合在线监测、能效分析、运行诊断的告警）。

## 架构

```
浏览器（Vue 3 + Element Plus + ECharts + Meta2d）
   │  REST /api/*，JWT Bearer
   ▼
Nginx（仅 Docker 部署时，反向代理）
   ▼
FastAPI 后端（backend/src）
   ├─ api/routes/   19 个路由模块；auth/ 负责 JWT 认证
   ├─ core/         Scheduler 意图路由 · TriggerEngine 一键/定时触发 · LangGraph 工作流引擎
   ├─ agents/       ChatAgent · AnalysisAgent · RootCauseAgent · WikiAgent
   ├─ tools/        8 个工具：实时监测 / 能效 / 耗差 / 对标 / 趋势 / 预警 / 根因 / wiki 检索
   ├─ diagnosis/    XGBoost 异动检测内核
   ├─ knowledge/    wiki 管理 · 文档解析 · 混合检索（BM25 + Embedding + RRF）
   ├─ skills/       技能注册与执行
   ├─ services/     LLM 网关 · 模型注册表 · 时序查询 · 数据导入
   ├─ data/ + db/   数据连接器（mock / real）· SQLite
   │
   ├─► SQLite  backend/data/gasturbine.db（时序 + 业务数据）
   └─► LLM     任意 OpenAI 兼容端点（智谱 / vLLM / Ollama），可选
```

两条执行路径：

- **对话**：用户输入 → `Scheduler` 按关键词识别意图 → 路由到对应 Agent → LLM 选择并调用工具 → 汇总作答。
- **直调**：面板按钮或定时任务 → `TriggerEngine` 直接调用工具，不经过 LLM。所以 LLM 不可用时，分析功能和全部 API 仍然可用。

| 层 | 技术 |
|---|---|
| 后端 | Python 3.12 · FastAPI · LangChain / LangGraph · APScheduler · SQLAlchemy + SQLite · PyJWT |
| 算法 | XGBoost 3.4.1（异动检测）· scikit-learn 1.9.1，均已钉版 |
| 前端 | Vue 3 · TypeScript · Vite · Element Plus · ECharts · Meta2d（燃机示意图）· Vue Flow（工作流编辑器） |
| 部署 | Docker Compose：后端 `python:3.12-slim`，前端 `node:22` 构建 + `nginx:alpine` 运行 |

## 快速开始

| 方式 | 环境要求 |
|---|---|
| Docker Compose（推荐） | Docker 20.10+、Compose v2、≥ 2 GB 磁盘 |
| 本地开发 | Python 3.12、Node.js ≥ 22 |

### Docker Compose

```bash
# 1. 准备后端环境变量（必须先做：compose 按文件挂载 backend/.env）
cp backend/.env.example backend/.env

# 2. 在项目根目录构建并启动
docker compose -f docker/docker-compose.yml up -d --build

# 3. 验证
curl http://localhost:8000/api/health      # {"status":"ok"}
```

- 前端 http://localhost:18081 ，后端 http://localhost:8000 ，接口文档 http://localhost:8000/docs
- 必须用 `docker compose` 启动，不要手动 `docker run`：前端 Nginx 依赖 compose 网络，用服务名 `backend` 找到后端。
- 修改对外端口：编辑 `docker/docker-compose.yml` 的 `ports`。
- 常用操作（均带 `-f docker/docker-compose.yml`）：`logs -f backend`、`restart`、`down`。

容器重建后不会丢失的数据：

| 宿主机 | 容器内 | 内容 |
|---|---|---|
| `backend/data` | `/app/data` | SQLite、LLM 与算法模型配置、检索索引、导入文件、对话会话 |
| `backend/knowledge` | `/app/knowledge` | wiki 知识库 |
| `backend/skills` | `/app/skills` | 界面创建或导入的技能 |
| `backend/.env` | `/app/.env` | 环境变量 |

定时任务、执行日志和工作流是内存存储，后端重启即丢失。

### 本地开发

```bash
# 后端（务必在 backend/ 目录下启动：.env 和数据库路径都相对于它）
cd backend
python -m venv venv
venv/Scripts/activate             # Linux / macOS: source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # 首次
uvicorn src.api.main:app --reload --port 8000

# 前端（另开终端）
cd frontend
npm install
npm run dev                       # http://localhost:5173，/api 代理到 localhost:8000
```

Windows 可直接双击 `start.bat`：在 `backend/venv` 创建虚拟环境、安装依赖、分两个窗口启动前后端并打开浏览器。

- 后端换端口时，同步修改 `frontend/vite.config.ts` 里代理的 `target`。
- 前端生产构建用 `npm run build`（含 `vue-tsc` 类型检查），产物在 `frontend/dist/`。Nginx 需配置 SPA 回退并把 `/api/` 反代到后端，可直接参考 `docker/frontend/nginx.conf`。

Python 必须是 3.12：XGBoost 权重是在 Python 3.12 + `xgboost 3.4.1` / `scikit-learn 1.9.1` 下重训的，与 Docker 镜像保持同版本，否则权重有加载风险。

## 配置

### 环境变量（`backend/.env`）

| 变量 | 默认值 | 说明 |
|---|---|---|
| `ZHIPU_API_KEY` | 占位符 | 智谱 API Key。**非空即默认走智谱**，不用智谱请留空 |
| `ZHIPU_CHAT_MODEL` | `glm-5` | 智谱对话模型 |
| `ZHIPU_EMBEDDING_MODEL` | `embedding-3` | Embedding 模型，wiki 向量检索用 |
| `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL_NAME` | 空 | 自建 OpenAI 兼容端点（vLLM / Ollama），未配智谱时生效 |
| `LLM_TEMPERATURE` | `0.3` | 采样温度 |
| `DATA_MODE` | `mock` | `mock` 或 `real`。`real` 读 SQLite 最新时序，库内无数据时自动回退 mock |
| `DATABASE_PATH` | `data/gasturbine.db` | SQLite 路径，相对 `backend/` |
| `DATA_RETENTION_DAYS` | `365` | 时序数据保留天数 |
| `JWT_SECRET_KEY` | 占位符 | **生产环境必须更换** |
| `JWT_EXPIRE_HOURS` | `24` | Token 有效期 |
| `ADMIN_DEFAULT_PASSWORD` | `admin123` | 首次启动创建 admin 用户所用 |

### LLM 接入（可选）

按以下优先级取模型配置：

1. **界面配置（推荐）**：在「模型管理」登记多个 OpenAI 兼容端点（公网 API 或本地模型），设置默认模型，并按场景（对话 / 根因诊断 / 知识库生成 / 分析问答）路由到不同模型；支持联通测试和 Key 掩码回显。配置持久化在 `backend/data/llm_models.json`。
2. **`.env` 回退**：界面里没有配置可用模型时生效。`ZHIPU_API_KEY` 非空走智谱，否则走 `LLM_BASE_URL`。

注意事项：

- LLM 不可用时，Agent 对话会返回提示，面板一键触发的分析和全部 REST API 不受影响；异动根因分析超时会降级为规则库结果并标注来源。
- 在「模型管理」改完配置后重启后端：Agent 对话的模型实例在后端启动时创建。
- Docker 容器里访问宿主机上的模型不能用 `localhost`：Docker Desktop 用 `host.docker.internal`，Linux 用宿主机 IP。
- wiki 向量检索的 Embedding 依赖智谱在线 API。纯内网环境下检索引擎初始化会失败并回退为关键词搜索。

### 登录与权限

- 默认账号 `admin / admin123`（首次启动创建）。生产环境务必改密（`PUT /api/auth/me/password`）并更换 `JWT_SECRET_KEY`。
- 角色：`admin` 可见全部菜单；`engineer`、`viewer` 看不到标 † 的三个管理菜单。
- 除 `/api/health`、`/api/auth/login`、`/api/auth/register`、`/docs`、`/openapi.json`、`/redoc` 外，所有 `/api/*` 请求都要带 `Authorization: Bearer <JWT>`。

## API 概览

完整端点列表见[部署指南 §3.4](docs/deployment-guide.md)，或启动后的 Swagger（`/docs`）。按前缀：

| 前缀 | 用途 | 主要端点 |
|---|---|---|
| `/api/health` | 健康检查 | `GET /` |
| `/api/auth` | 登录与账号 | `POST /login`、`GET /me`、`PUT /me/password` |
| `/api/monitoring` | 在线监测 | `GET /realtime`、`GET /efficiency-trend` |
| `/api/analysis` | 能效分析 | `POST /efficiency`、`/loss`、`/benchmark`、`/decomposition`、`/root-cause`、`/daily-loss`、`/historical-loss`、`/qa` |
| `/api/diagnosis` | 运行诊断 | `POST /analyze`、`GET /jobs/{job_id}`、`GET /results/{result_id}/summary`、`/series`、`/report`、`POST /results/{result_id}/llm-analysis` |
| `/api/warning` | 告警与告警中心 | `GET /list`、`GET /center`、`GET /{id}` |
| `/api/chat` | 对话 | `POST /message`、`POST /export-docx`、`/sessions`（会话管理）、`WS /ws` |
| `/api/schedule` | 调度 | `/tasks`、`POST /trigger`、`GET /logs` |
| `/api/knowledge` | 知识库 | `/knowledge/wiki/*`（词条、上传、图谱、问答）、`/knowledge/rules`、`/knowledge/vector-sources`、`/knowledge/causal-graph` |
| `/api/models` | 模型管理 | `/llm-models`（含 `/test`）、`PUT /llm-models-routing`、`/ml-models` |
| `/api/skills` | 技能 | 增删改查、`POST /{name}/execute`、`POST /import`、`GET /{name}/export` |
| `/api/workflow` | 工作流 | `/list`、`/templates`、`/node-types`、`POST /{id}/execute` |
| `/api/data-import` | 数据导入 | `POST /upload`、`GET /jobs`、`POST /{job_id}/execute` |
| `/api/historical` | 历史分析 | `GET /range`、`/query`、`/stats`、`/parameters/{key}/trend` |
| `/api/dictionary` | 数据字典 | `/parameters`（含模板 / 导入 / 导出）、`/baselines`、`/benchmark-indicators`、`/loss-variables` |
| `/api/data-source` | 数据源 | 增删改查、`POST /{id}/test` |
| `/api/integration` | 接口管理 | `/apis`（含 `POST /{id}/test`）、`GET /logs` |
| `/api/users`、`/api/organizations` | 系统管理 | 用户与组织的增删改查、角色与密码 |

## 数据说明

- **存储**：SQLite 单库 `backend/data/gasturbine.db`，存时序数据、参数字典、问答历史、用户等。表结构在启动时自动创建和迁移，无需手工建表。
- **时序数据**：在「扩展功能 → 数据导入」上传 xlsx / csv（或调 `/api/data-import/upload`）。导入后即可驱动历史分析、耗差分析和数据问答。
- **Mock 与真实数据**：实时监测和能效趋势由 `DATA_MODE` 决定；能效分析和对标分析目前始终使用模拟数据，尚未接真实数据源。**耗差分析不 mock**，只读导入数据里已算好的耗差值。
- **耗差数据契约**：耗差分析按命名约定取数：`{因素}_coalLossValue`（对标基准）、`{因素}_optimalLossValue`（对标最优）、`{因素}_value`（过程值）、`{因素}_referValue`（基准值）。缺字段的因素会被跳过，所以耗差结果为空时先检查导入文件是否带这些列。详见部署指南 §7.2。
- **异动检测模型**：XGBoost 权重随代码放在 `backend/src/diagnosis/models/hd1_97/`。训练离线进行（入口 `backend/src/diagnosis/train.py`），系统只负责推理。判定口径：预测值落在分位区间外且 |实际值 − 预测值| > 4 记为异常，再按测点组合切分事件窗。

## 常见问题

| 现象 | 排查 |
|---|---|
| 前端页面数据全是 0 | 后端没起来，或代理端口不一致。访问 `http://localhost:8000/api/health` 确认；后端换了端口就同步修改 `frontend/vite.config.ts` |
| 对话提示 LLM 不可用或调用失败 | 检查「模型管理」或 `.env` 里的端点和 Key；容器内访问宿主机模型用 `host.docker.internal`。不影响面板分析和 API |
| 耗差分析结果为空 | 导入数据缺少 `_coalLossValue` 等耗差字段，见上文「耗差数据契约」 |
| 数据问答超时 | 该功能要依次跑耗差分析、知识库检索和 LLM 生成。确认 LLM 可达，并缩小查询时段 |
| 前端容器反复重启，日志报 `host not found in upstream "backend"` | 没用 compose 启动，或后端容器不在 compose 网络里。执行 `docker compose -f docker/docker-compose.yml up -d --force-recreate` |

更多问题见部署指南 §6。

## 目录结构

```
.
├── backend/                  # FastAPI 后端
│   ├── requirements.txt
│   ├── .env.example          # 环境变量模板
│   ├── src/
│   │   ├── api/              # 入口 main.py + routes/
│   │   ├── agents/  core/  tools/
│   │   ├── diagnosis/        # XGBoost 异动检测（含 models/hd1_97 权重）
│   │   ├── knowledge/  skills/  services/
│   │   ├── data/  db/  auth/
│   │   └── config.py         # 环境变量定义
│   ├── data/                 # 运行期数据（不入库）：SQLite、模型配置、检索索引
│   ├── knowledge/            # 运行期 wiki 知识库（不入库）
│   └── skills/               # 运行期技能目录（不入库）
├── frontend/                 # Vue 3 前端
│   └── src/{api,views,components,stores,router,types}
├── docker/                   # docker-compose.yml + 前后端 Dockerfile + nginx.conf
├── knowledge/                # 知识库规则范式（raw/ 只读 + wiki/ 五类词条）
├── docs/                     # PRD、部署指南
├── start.bat                 # Windows 本地一键启动
└── README.md
```

根目录的 `app.py`、`requirements.txt`、`generate_diagrams.py` 是早期 Streamlit 原型的遗留，所依赖的模块已不存在，不是当前入口。后端入口是 `backend/src/api/main.py`。

## 文档与路线图

| 文档 | 内容 |
|---|---|
| [PRD v2.0](docs/gas-turbine-agent-prd.md) | 需求与导航映射、运行诊断算法口径、KPI、技术约束、风险评估、Phase 6 规模化评估 |
| [部署指南](docs/deployment-guide.md) | 手工部署、Nginx 示例、LLM 接入、耗差数据契约、FAQ |

| 阶段 | 内容 | 状态 |
|---|---|---|
| Phase 1 | Agent 调度框架、分析工具、Vue 仪表盘、Mock 数据层、LLM 降级 | ✅ 完成 |
| Phase 2 | 能效监测、逐级分解、根因推理 | ✅ 完成 |
| Phase 3 | 知识库、工作流编排、技能、登录认证与用户组织、数据导入 | ✅ 完成 |
| Phase 4 | 导航重构、部件级在线监测、每日与历史耗差、运行诊断（XGBoost 融入）、模型管理 | ✅ 完成 |
| Phase 5 | 健康评估、多机组、容错与安全加固等生产化增强 | 远期 |
| Phase 6 | 规模化升级（1000 测点 / 20 并发）：时序库、采集链路、任务拆分、LLM 并发、检索本地化 | ⏳ 待方案定稿 |

当前阶段明确不做：控制指令下发、移动端适配、多机组切换、模型训练界面。
