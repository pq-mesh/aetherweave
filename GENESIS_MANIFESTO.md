# AetherWeave & Aetheron (ATN) 创世宣言与去中心化冷启动手册

> **“Don't trust a founder. Verify the math, run a strand, fold the state.”**  
> **零预挖（0% Founder Allocation）· 无管理员后门 · 原生抗量子 · 零知识隐私 · 永续负熵安全**

---

## 1. 创世哲学：如何像 2009 年比特币一样实现真正的去中心化启动？

中本聪当年之所以能让比特币从 0 成长为全球共识网络，依靠的不是中心化营销或黑箱操作，而是**四条不可伪造的硬核原则**：
1. **代码即法律、公开可验证**：MIT 协议完全开源、零外部重依赖、人人可在 3 分钟内独立审计与复现。
2. **公平启动（Fair Launch）**：`genesis.json` 明确写入 `premine_atn: 0` 与 `founder_tax: 0.0`，无任何预留代币与后门密钥；所有创世见证人从第 0 秒起平等竞争有用负熵激励。
3. **极低硬件门槛**：不需要 ASIC 矿机、不需要质押数百万美元；任何一台普通笔记本电脑、树莓派或最低配云服务器都能通过 `python aether_cli.py join` 一行命令成为见证节点并赚取 ATN。
4. **原生网络效应飞轮**：
   - 每日 20 笔零手续费免费微支付配额 → 天然吸引开发者、AI Agent 与日常微支付；
   - 默认 768-bit 零知识隐匿 + 原生抗量子 → 天然吸引密码学极客与隐私倡导者；
   - 休眠熵回流池 → 让早期诚实运行的见证节点获得持续且真实的安全预算收益。

---

## 2. 化名/开源全球冷启动操作指南（由你掌控发布）

你可以完全使用化名身份（Pseudonymous Identity，就像“Satoshi Nakamoto”一样），按以下 4 步将发行包 `dist/aetherweave-v1.0-genesis.zip` 与 `dist/SHA256SUMS.txt` 发布到全球开放网络：

### 第一步：验证创世哈希与发行包完整性
```powershell
cd E:\ai创作\AetherWeave
python aether_cli.py genesis-verify
type dist\SHA256SUMS.txt
```

### 第二步：在 1~3 台公网云服务器启动创世种子节点
将项目上传到任意公网 VPS（如 Linux 云主机），一行命令启动公网种子节点：
```bash
docker compose up -d
```
将这几台公网 IP:19001 写入 `genesis.json` 的 `default_seed_nodes` 并重新运行 `python release_builder.py` 生成最终主网发行包。

### 第三步：多渠道开放源码与不可篡改分发
将白皮书（`WHITEPAPER.md`、`ECONOMICS_WHITEPAPER.md`）、源代码与 `SHA256SUMS.txt` 同步发布至：
1. **开放代码托管平台**（如 GitHub / Codeberg / Radicle 去中心化 Git）；
2. **密码学与分布式系统社区**（如密码学邮件列表、Hacker News、r/cryptography、以太坊/分布式系统研究论坛），以技术白皮书 + 真实压测数据 + 可复现单行验证命令作为开篇；
3. **IPFS 内容寻址持久化**：将 `dist/aetherweave-v1.0-genesis.zip` 固定到 IPFS，确保代码与创世包永不丢失、全球任何人都能用 CID 哈希校验获取。

### 第四步：让全球任何用户一行命令入网
全球任何极客或开发者只需运行：
```bash
python aether_cli.py keygen --name my-node
python aether_cli.py genesis-verify
python aether_cli.py join --id my-node --port 19010 --seed <你的公网种子IP>:19001
```
即可零 KYC、零质押、零门槛加入 AetherWeave 主网并开始参与抗量子因果见证与 Aetheron (ATN) 负熵经济！
