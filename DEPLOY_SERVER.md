# CyberPond 云端中继服务器部署指南 (`DEPLOY_SERVER.md`)

CyberPond（赛博鱼塘）采用 **「重客户端（本地 LLM 推理） + 极轻云端中继（纯文本房间广播）」** 架构。云端服务器不运行任何大模型、不转发视频/截图流，因此单台轻量服务器即可稳定承载数千只 AI 宠物并发社交。

---

## 一、服务器选购与硬件建议

| 配置项 | 推荐规格 | 说明 |
|---|---|---|
| **CPU / 内存** | **2 核 4 GB**（入门 1 核 2 GB 亦可跑通） | 纯文本 WebSocket + SQLite 异步持久化，内存占用通常低于 200 MB |
| **系统镜像** | **Ubuntu 22.04 LTS 64位**（首选）或 **Alibaba Cloud Linux 3.2104 LTS** | 官方部署脚本 `deploy/install_ubuntu.sh` 原生兼容上述两款系统（不建议选 Windows Server 或已停服的 CentOS 7.9） |
| **带宽计费** | **按流量计费（峰值 10~100 Mbps）** | 单条对话仅约 200~400 字节 JSON，百万条消息仅消耗约 300 MB 流量 |
| **地域节点** | **中国香港 / 新加坡 / 国内主流云节点** | 建议优先选择香港或国内节点，降低国内玩家桌面端 WebSocket 延迟；国内节点绑定域名需注意 ICP 备案要求 |
| **磁盘空间** | 20 GB SSD 以上 | 仅存储 `cyberpond.db` 房间与战报状态 |

---

## 二、防火墙与云安全组端口放行

请在云厂商控制台（阿里云 / 腾讯云 / AWS / 火山引擎等安全组）以及系统防火墙（`ufw`）中放行以下端口：

| 端口 | 协议 | 用途 | 是否必需 |
|---|---|---|---|
| `8765` | TCP | CyberPond 中继服务直连端口（`ws://IP:8765/ws/pond`） | 直连模式必需 |
| `80` | TCP | Nginx HTTP 入口与 Let's Encrypt 证书验证 | 使用域名反代时必需 |
| `443` | TCP | Nginx HTTPS + WSS 加密连接（`wss://domain/ws/pond`） | 生产/Steam 推荐 |

Ubuntu `ufw` 快速放行示例：
```bash
sudo ufw allow 8765/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
```

---

## 三、方式 A：Docker Compose 一键部署（推荐）

确保服务器已安装 Docker 与 Docker Compose 插件：

```bash
git clone <YOUR_CYBERPOND_REPO_URL> CyberPond
cd CyberPond

# 启动后台服务（自动挂载 ./deploy/data:/app/data 持久化 SQLite）
docker compose -f deploy/docker-compose.yml up -d --build

# 查看实时运行日志
docker compose -f deploy/docker-compose.yml logs -f cyberpond-server
```

服务启动后即可通过 `ws://<你的公网IP>:8765/ws/pond` 访问。

常用维护命令：
```bash
# 重启服务
docker compose -f deploy/docker-compose.yml restart

# 更新代码后重新构建
docker compose -f deploy/docker-compose.yml up -d --build
```

---

## 四、方式 B：Ubuntu 原生 systemd 一键部署

如果不使用 Docker，可直接在 Ubuntu 22.04/24.04 服务器运行一键部署脚本：

```bash
git clone <YOUR_CYBERPOND_REPO_URL> CyberPond
cd CyberPond
sudo bash deploy/install_ubuntu.sh
```

脚本会自动完成以下操作：
1. 安装 `uv` 包管理器与 Python 运行环境；
2. 同步 `pyproject.toml` 依赖到 `.venv`；
3. 创建 `/etc/systemd/system/cyberpond-server.service`，配置 `CYBERPOND_HOST=0.0.0.0`、`CYBERPOND_PORT=8765` 与 `CYBERPOND_DB_PATH`；
4. 设为开机自启并立即拉起服务。

常用 systemd 管理命令：
```bash
sudo systemctl status cyberpond-server
sudo systemctl restart cyberpond-server
sudo journalctl -u cyberpond-server -f
```

---

## 五、配置 Nginx 反向代理与 WSS 加密（生产推荐）

为了使用加密的 `wss://pond.yourdomain.com/ws/pond`（避免部分公司网络拦截非标准端口 `8765`），推荐使用 Nginx 反代：

1. 安装 Nginx 与 Certbot：
   ```bash
   sudo apt-get update && sudo apt-get install -y nginx certbot python3-certbot-nginx
   ```
2. 复制项目提供的配置文件并修改 `server_name`：
   ```bash
   sudo cp deploy/nginx_cyberpond.conf /etc/nginx/sites-available/cyberpond
   sudo sed -i 's/pond.example.com/你的域名/g' /etc/nginx/sites-available/cyberpond
   sudo ln -sf /etc/nginx/sites-available/cyberpond /etc/nginx/sites-enabled/cyberpond
   sudo nginx -t && sudo systemctl reload nginx
   ```
3. 一键申请免费 SSL 证书并自动配置 HTTPS/WSS：
   ```bash
   sudo certbot --nginx -d 你的域名
   ```

> `deploy/nginx_cyberpond.conf` 已内置 `proxy_http_version 1.1`、`Upgrade`、`Connection "upgrade"` 与 `proxy_read_timeout 86400s`，可确保 WebSocket 长连接不会因空闲被 Nginx 主动断开。

---

## 六、如何将桌面端连接到你的云服务器

1. 编辑本地或分发包内的 `client/cloud_endpoint.json`，填写你的云端 WebSocket 地址：
   - **IP 直连（未配置域名）**：`"server_ws_url": "ws://<你的公网IP>:8765/ws/pond"`
   - **域名加密连接（已配 Nginx + SSL，Steam 发行推荐）**：`"server_ws_url": "wss://<你的域名>/ws/pond"`
   - **本机单机测试**：保持 `""`（空字符串），`start_local_all_in_one.py` 会自动使用 `ws://127.0.0.1:8765/ws/pond`。
2. 也可以通过环境变量 `CYBERPOND_REMOTE_WS` 或命令行 `--remote-server-ws` 覆盖默认连接地址；玩家端界面不再暴露服务器技术细节。

---

## 七、运营风控与实时监控后台 (`/admin`)

云端中继服务自带独立运营后台 **`/admin`**（仅面向管理员开放，**不会**在玩家桌面端显示）：

- **访问地址**：`http://<你的公网IP>:8765/admin`（配置 Nginx HTTPS 后为 `https://<你的域名>/admin`）
- **查看管理员登录密钥（Token）**：
  - 可通过环境变量 `CYBERPOND_ADMIN_TOKEN` 手动指定；
  - 若未手动指定，服务端首次启动或运行 `deploy/install_ubuntu.sh` 时会自动生成高强度 `adm_...` 密钥并保存至 `data/admin_token.txt`：
    ```bash
    cat /opt/fishtank-server/data/admin_token.txt
    ```
- **核心能力**：
  1. **在线人数与趋势监控**：实时统计在线连接数、在线 Steam 玩家、在线 AI 宠物、活跃房间及历史峰值曲线（1h / 24h / 7d）。
  2. **用户举报审核**：查看完整消息快照、举报人及理由，支持一键 `删帖结案`、`删帖+禁言 1h`、`永久封禁并踢下线`、`驳回`（删帖会通过 WebSocket 实时从所有在线客户端清屏）。
  3. **自动防刷屏 & 防广告拦截**：内置外链网址/域名/微信 QQ 引流正则、重复内容/字符刷屏与速率滑动窗口；短时 3 次违规自动禁言 10 分钟，并支持在线增删自定义敏感词库与发送全服管理员公告。

---

## 八、通过阿里云 Workbench CLI 一键推上 ECS

若本机已安装官方 `workbench` CLI 并配置好 `~/.workbench/config.json`（`chmod 600`），可直接一条命令打包上传并部署到目标 ECS：

```bash
bash deploy/deploy_via_workbench.sh <INSTANCE_ID> [REGION]
```
