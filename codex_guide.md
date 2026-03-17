下面这份说明主要针对命令行版 Codex CLI，基于我刚在本机读取到的帮助信息整理，当
  前版本是 codex-cli 0.114.0，时间为 2026-03-17。如果你说的 Codex 是网页端或 IDE
  插件版，操作会有差异。

  快速上手
  最常见的使用方式其实只有 4 种：

  codex
  codex "帮我阅读这个仓库并说明如何启动"
  codex -C /path/to/project
  codex resume --last

  常见登录方式：

  codex login
  codex login status
  printenv OPENAI_API_KEY | codex login --with-api-key

  常见非交互用法：

  codex exec "检查 backend 目录里是否有明显的安全问题"
  codex review --uncommitted
  codex review --base main

  常用命令

| 命令                          | 用途                                   |
| ----------------------------- | -------------------------------------- |
| codex                         | 启动交互式会话                         |
| codex "提示词"                | 带初始任务启动交互会话                 |
| codex exec "提示词"           | 非交互执行一次任务                     |
| codex review --uncommitted    | 审查当前未提交改动                     |
| codex review --base main      | 审查相对某分支的改动                   |
| codex resume --last           | 恢复最近一次会话                       |
| codex login                   | 登录                                   |
| codex login status            | 查看登录状态                           |
| codex logout                  | 退出登录                               |
| codex completion zsh          | 生成 shell 自动补全                    |
| codex mcp list                | 查看已配置的 MCP 服务                  |
| codex mcp add ...             | 添加 MCP 服务                          |
| codex apply <TASK_ID>         | 把某个任务生成的 diff 应用到当前工作区 |
| codex sandbox linux `<cmd>` | 在 Codex 沙箱里运行命令                |

  高频参数
  这些参数最值得记住：

| 参数                  | 作用                            |
| --------------------- | ------------------------------- |
| -C `<DIR>`          | 指定工作目录                    |
| -m `<MODEL>`        | 指定模型                        |
| -i `<FILE>`         | 给初始任务附带图片              |
| -c key=value          | 覆盖 ~/.codex/config.toml 配置  |
| -p `<PROFILE>`      | 使用某个配置 profile            |
| -s read-only          | 只读沙箱，适合分析/审查         |
| -s workspace-write    | 可写工作区，适合正常开发        |
| -s danger-full-access | 完全访问，风险高                |
| -a untrusted          | 只有可信命令免审批              |
| -a on-request         | 由模型判断何时申请审批          |
| -a never              | 不向用户申请审批                |
| --full-auto           | 等价于较顺手的自动执行组合      |
| --search              | 开启联网搜索能力                |
| --add-dir `<DIR>`   | 追加可写目录                    |
| --no-alt-screen       | 禁用全屏 TUI，保留终端滚动历史  |
| --json                | 以 JSONL 输出事件，适合脚本集成 |
| -o `<FILE>`         | 把最后一条消息输出到文件        |

  推荐工作流

1. 先读代码，不急着改：

  codex -C /home/troy/workspace/Panda "先阅读 backend 和 frontend 的结构，告诉我
  启动方式，不要改代码"

2. 让它直接修一个问题：

  codex -C /home/troy/workspace/Panda "修复前端登录页按钮重复提交的问题，修改后
  做最小验证"

3. 做一次代码审查：

  codex review --uncommitted
  codex review --base main

4. 做 CI/脚本化调用：

  codex exec --json --output-last-message result.txt "检查这个仓库的 Python 依赖
  风险"

5. 恢复上下文继续做事：

  codex resume --last

  使用技巧

1. 提示词尽量写成 4 段：目标、范围、约束、验收标准。
   示例：修复上传接口 500 错误；只改 backend/services；不要改数据库结构；最后
   给出验证命令。
2. 如果任务复杂，先让它“只分析不修改”。
   示例：先定位问题并给方案，确认后再改。
3. 明确限制修改范围，效果会明显更稳。
   示例：只允许修改 frontend/src/views 和 frontend/src/api。
4. 让它自己验证，但说明验证强度。
   示例：修改后跑最小可行验证，不要跑全量训练。
5. 做代码审查时优先用 codex review，不要直接让它泛泛评价。
   review 更偏向找 bug、回归风险、缺失测试。
6. 日常开发推荐：
   -s workspace-write -a on-request
   这是比较平衡的组合，既能改代码，又不会默认无限放权。
7. 纯阅读、排查、架构理解推荐：
   -s read-only
   这样更安全，也能减少误操作。
8. --dangerously-bypass-approvals-and-sandbox 尽量不要用。
   这个选项适合已经在外层被严格隔离的环境，不适合普通本机开发。
9. 用 resume --last 保留上下文，效率很高。
   连续修同一个仓库时，不必每次重新解释背景。
10. 在 tmux、zellij、远程终端里，常加 --no-alt-screen。
    这样不会丢掉历史输出，排查问题更方便。
11. UI/前端任务可以直接带图：

  codex -i screenshot.png "按这张图调整页面布局"

12. 需要最新资料时再开 --search，普通仓库任务没必要默认联网。

  codex
  codex "读取项目并告诉我怎么启动"
  codex -C /path/to/repo
  codex login
  codex login status
  codex completion bash
  codex mcp list

13. 旧对话
    找旧会话最直接的命令是：

  codex resume
  codex resume --last
  codex resume --all

14. 不问是否自行执行

codex -a never -s danger-full-access
