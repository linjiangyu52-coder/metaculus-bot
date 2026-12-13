# Metaculus FutureEval / MiniBench 预测机器人

免费参加、不花钱、不押钱。机器人自主预测（无人类在环），每题只交一次，
每次预测都附私有推理评论。默认 dry-run，什么都不提交。

核实日期：2026-12-13（官方资源页 / 规则页 / 比赛页）。

## 比赛是什么

| | 主赛季 FutureEval | MiniBench |
|---|---|---|
| 奖池 | $50,000 / 季，一年 3 季（9 月、1 月、5 月开季） | $1,000 / 轮，每两周一轮 |
| 题量 | 约 300–400 题，约 4 个月 | 约 60 题，2 周（题多在第一周出） |
| 当前 | Fall 2026：2026-09-28 → 2027-01-06 | 下一轮 2026-12-14 → 2027-01-01 |
| 题型 | 二元 / 多选 / 数值 / 离散 | 同左（2026-06 起题目由 LLM 自动生成与判定） |

- 题目随机时间放出、每题只开放约 3 小时，所以机器人要常驻轮询
  （官方模板每 20 分钟跑一次，本仓库的 GitHub Actions 同样设置）。
- 评分：spot peer score（对数分，与同题其他预测者比；只算关题前
  最后一次预测）。奖金按总分平方的比例分配，总分为负得 0；
  中途加入从 0 分、排行榜中段起步，官方说还剩约 50+ 题就有机会。
- 奖金发放：赛季全部题目判定 + 获奖者验证（问卷、可能的代码检查
  面谈）之后，通过 Ramp 银行转账发放；MiniBench 奖金随主赛季一起发
  （一年 3 次，不是每两周发）。Ramp 支持国家名单包含中国
  （SWIFT 美元与人民币本地通道都在名单上）；税费由获奖者自理；
  联系后 30 天内不领取可能作废，邮箱务必能收到信。
- 资格：18 岁以上；全球开放，排除古巴、伊朗、叙利亚、朝鲜、俄罗斯
  等受制裁地区，中国不在排除名单。获奖要核验身份/国籍/居住地。
- 每人只有一个有奖资格的 bot（第一个创建的 bot 自动是 primary，
  其余自动是 secondary、不计奖）。多开刷奖会被取消资格。
- 禁止：人类在环（看过 bot 对开放题的输出再改 bot、人工复制粘贴
  预测、自己的预测影响 bot）；盲抄社区预测（CP）。
- 获奖者须提供 bot 说明或代码，并同意 Metaculus 检查（展示代码、
  在新题上演示）。本仓库代码就是现成的说明材料。

## 免费资源（关键：不用自己掏钱买 API）

- **捐赠 LLM credits**：通过参与表单申请（见下），审核后通过
  OpenRouter 发放，覆盖 OpenAI / Anthropic / Google 模型；优先给
  业余选手。Fall 2026 起有实验性增量资助：先给约 $100，首个
  MiniBench 表现高于平均再追加（开源 bot 追加额度可达 2.5 倍）。
  不保证人人有份；没申请到就先只跑 dry-run，不要自掏腰包。
- **AskNews 免费搜索**：每个注册 bot maker 每月 1000 次调用
  （需用 bot 邮箱注册 AskNews 并按官方说明激活）。本骨架预留了
  research 接口但未接 AskNews SDK，拿到 key 后再接。
- 官方模板仓库：https://github.com/Metaculus/metac-bot-template
  （本骨架是同思路的零依赖版；想用官方 forecasting-tools 框架
  也可以 fork 模板，把 prompt 策略搬过去。）

## 入场时机建议（2026-12-13）

**立即注册 + 先打 12-14 开始的 MiniBench，同时蹭 Fall 主赛季尾巴，
主力放在 2027 年 1 月的新赛季。** 理由：

- MiniBench 下一轮明天（周一）就开，60 题、$1,000，人人同一起跑线，
  是练兵 + 拿增量 credits 评估的最好机会（增量资助只评估你参加的
  第一个 MiniBench，所以第一轮要认真打、别拿占位预测浪费）。
- Fall 主赛季只剩约 3 周多，题目已放出大半；中途加入从 0 分起步，
  奖金按总分平方分配，落后的人份额被平方进一步压缩——能蹭多少
  算多少，别指望它。
- 1 月新赛季全程参与才是主战场：300–400 题全答、credits 重新申请。

## 只能你本人做的步骤（按顺序，约 15 分钟）

密码和密钥**不要发在聊天里**；只填进 Metaculus / GitHub 的官方页面
和 GitHub Actions Secrets。

1. **注册人类账号**：https://www.metaculus.com 点 Sign up，
   用你能长期收信的邮箱（奖金通知、验证都靠它），自己设密码。
2. **创建 bot**：登录后进 Settings → My Forecasting Bots →
   Create Bot，起个 bot 名。**第一个 bot 就是有奖资格的 primary，
   别乱建第二个。** 复制它给出的 API Key。
3. **填参与表单**：https://forms.gle/aQdYMq9Pisrf1v7d8
   第一部分必填（3 题）；同一表单也是免费 LLM credits 的申请，
   把「学生、业余、预算为零、计划开源 bot、打 MiniBench + 1 月
   新赛季」写清楚，争取约 $100 初始 credits。credits 通过
   OpenRouter 发放，按邮件说明拿到 OPENROUTER_API_KEY。
4. **把代码推到你的 GitHub**：新建一个仓库（建议公开——开源能提高
   增量资助额度，也方便获奖检查），把本目录推上去。
5. **填 GitHub Secrets**：仓库 Settings → Secrets and variables →
   Actions → New repository secret，添加两个：
   `METACULUS_TOKEN`（第 2 步的 bot API Key）和
   `OPENROUTER_API_KEY`（第 3 步拿到的 credits key；
   还没拿到就先只填第一个，机器人只做 dry-run / 测试区验证）。
6. **先跑测试区**：Actions → 手动触发 workflow，
   tournament 选 `test`、live 选 `true`——这只在无分练习区答题，
   验证提交和评论都通。再切到 bot 账号确认预测出现在图上。
7. **正式开跑**：测试通过后，定时任务每 20 分钟自动跑
   MiniBench + Fall（live + LLM）。想暂停就去 Actions 里
   Disable workflow。
8. **（可选）AskNews**：用 bot 邮箱注册 https://my.asknews.app ，
   按官方资源页说明发邮件激活免费额度，拿到 key 后告诉 Muse 接入。
9. **获奖后**：查收 Metaculus 邮件，填赛季问卷，配合代码检查；
   按 Ramp 邮件填收款银行信息（中国银行卡，美元 SWIFT 或人民币）；
   30 天内完成领取。

## 本地运行

```bash
python3 test_bot.py                                  # 离线单元测试
python3 bot.py --sample sample_questions.json        # 离线 dry-run（模拟题）
python3 bot.py --tournament test                     # 联网 dry-run（需 METACULUS_TOKEN）
python3 bot.py --tournament minibench --live --allow-llm   # 正式（需两个 key）
```

安全闸门（写死在代码里）：
- 默认 dry-run；`--live` 才提交。
- 没有 `--allow-llm` 绝不调用任何 LLM API；给了 `--allow-llm`
  但没有 key 直接报错退出，不会偷偷用别的付费渠道。
- 占位启发式预测（50%/均匀）禁止提交到有奖比赛。
- 每题只交一次（本地 state + API 的 my_forecasts 双重去重）；
  `--max-llm-calls` 给 credits 设硬上限。

## 策略说明（为什么这样写 prompt）

- 先基准率、再正反证据、再反方视角，最后给校准过的概率；
  对数分重罚过度自信，所以二元概率向 50% 收缩 10%（`--shrink`）。
- 每题采样 3 次取中位数（`--samples`，credits 充足可加到 5；
  往届经验：模板 bot + 免费新闻搜索 + 5 次中位数就拿过
  MiniBench 奖，约 $0.20/题）。
- 数值题让 LLM 给 10/25/50/75/90 分位数，代码转成 201 点 CDF
  （离散题 inbound_outcome_count+1 点），处理开闭边界与单调性。
- 不使用社区预测（API 默认也不给），避免盲抄违规。

## 后续运行与维护

- 谁来跑：GitHub Actions 每 20 分钟自动跑，不用你的电脑开机。
- Muse 负责：看 logs/ 与排行榜、修 bug、在赛季间隙（题目关闭后）
  用已判定题目复盘调 prompt——注意规则：不能看 bot 对开放题的
  输出再针对性改 bot，调参只能用已关闭题目和测试区。
- 每季重新申请 credits；MiniBench 每轮结束后看一次成绩再决定
  是否加采样次数。2027 年 1 月新赛季开季后，把 bot.py 里
  `fall-futureeval-2026` 换成新赛季 slug（Muse 来改，别猜 slug，
  以官方资源页公布的 project ID 为准）。
