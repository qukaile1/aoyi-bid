# 维护者发布流程

## 准备

使用专用开发分支。仓库只允许发布通用规则、脚本、测试和公开文档。检查文件清单和历史，不提交客户或团队资料、报价、联系方式、密钥、个人路径、未授权作品或真实项目文件。测试使用构造数据。只有维护者需要 GitHub 写入权限。

1. 使用相同的三段式版本号修改 `plugins/aoyi-bid/.codex-plugin/plugin.json`、技能的 `SKILL.md` 和 `scripts/setup_skill.py` 中的 VERSION。同时更新 CHANGELOG、说明和适用的迁移测试。技能内的文件必须是 UTF-8、LF 换行。授权声明在 LICENSE 与技能 LICENSE.md 保持一致。
2. 在仓库根运行下列命令。首条命令会覆盖哈希清单，必须先审看待发布改动。包含文档渲染测试时需 reportlab、pypdf 和 pypdfium2。
3. 在临时 CODEX_HOME 测试无参数核对、新装、升级、已有本地改动保护、回退和离线流程。再用 Codex 新会话测试真实加载，检查是否误装两份同名技能。

```sh
python3 tools/package.py --refresh --check
python3 -B -m unittest discover -s tests
python3 plugins/aoyi-bid/skills/aoyi-media-bid/scripts/setup_skill.py
python3 tools/package.py
```

## 发布

- 审查 Git 差异，在稳定后合入 main。插件市场直接读取 main，请控制测试和正式版边界。
- 将本次提交标为 v主.次.修订 的 Git 标签，在本仓库创建同名的 GitHub 正式 Release。上传 dist 目录的 aoyi-media-bid.zip、quickstart.pdf、SHA256SUMS。标为最新正式发布，保持三个附件名称固定。仅更新分支不会触发独立版更新提醒。
- 用未登录环境下载附件，复核摘要。运行安装包内的 `python3 -B aoyi-media-bid/scripts/check_update.py --json` 确认返回 current，验证上一公开版能看到 update_available。首次公开版以前的 V3.1 需手动迁移。回归 V3.1.0、V3.2.0、V3.3.0 的真实原包，分别验证备份升级与本地改动保护。
- 发布后如有故障，使用新修订号发布修复或回退后的内容。不要替换已发布标签下的安装包。工作中的项目不要中途切换版本。

## 分叉仓库

检查端点固定指向 qukaile1/aoyi-bid 的 GitHub Releases。分叉后如独立维护，请在 scripts/check_update.py 中修改 REPO，同时更新文档、链接、市场名称及校验清单，避免误查上游。
