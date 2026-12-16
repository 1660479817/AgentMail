# 站点改进 · 暂不做

> 来源：2026-12-02 对 https://agentmail.llmworld.net/ 的审计；经讨论后明确延后。
> 做了什么见同轮改动（code-split / 字体自托管 / Hero preload / og:image / robots+sitemap / Nav CTA / logos 文案 / 语言切换对比度）。

## 产品与内容（明确不管）

- 定价页 / 免费额度说明
- Footer 法律链接（Privacy / Terms / DPA）
- FAQ（隐私 / 能不能读信 / 数据在哪）
- 首页真实产品界面截图

## 工程与 SEO（现在没必要）

| 项 | 为什么现在不做 |
|---|---|
| 切语言时改 `html lang` | 中文版无独立 URL，爬虫抓不到；几乎不带来流量或转化 |
| 路由切换更新 `title` / `description` | 全站路由级仍不做；**仅 `/login` 已单独设 title**（`Sign in — llmworld`） |
| skip-to-content | 无无障碍合规压力，当前流量以鼠标/触控为主 |
| `/zh/` 路径 + hreflang | 要拆路由或预渲染，成本高；获客不靠中文搜索时 ROI 差 |
| JSON-LD | 没有稳定收录与外链时富结果收益极低 |
| 全局多个 h1 专项 | SPA 各路由各一个 h1 合理，不是 bug |
| 信封嵌套焦点/读屏专项 | 无真实残障用户反馈前，专项投入难验证 |
