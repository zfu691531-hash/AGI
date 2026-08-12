# Sophie Desktop Jarvis：开源复用蓝图

调研日期：2026-08-10。目标不是再造一个大而全的助手，而是让 Sophie 组合成熟开源能力，同时继续拥有产品界面、用户数据、审批、安全、记忆和运行审计。

## 选型结论

| 能力 | 采用 | 许可证 | 用法 |
| --- | --- | --- | --- |
| Agent Runtime | [Hermes Agent](https://github.com/NousResearch/hermes-agent) `v2026.8.3` | MIT | 直接集成 Runs API、工具循环、审批、停止和会话 |
| 桌面控制 | [CUA Driver](https://github.com/trycua/cua) `0.19.2` | MIT | 直接使用 macOS AX、后台截图和输入注入；不复制实现 |
| 实时语音 | [LiveKit Agents](https://github.com/livekit/agents) | Apache-2.0 | 继续使用现有 WebRTC、打断、VAD 和数据通道 |
| 离线 ASR | [Sherpa-ONNX](https://github.com/k2-fsa/sherpa-onnx) | Apache-2.0 | 继续使用现有普通话/英语流式识别 |
| 唤醒词 | [LiveKit WakeWord](https://github.com/livekit/livekit-wakeword) | Apache-2.0 | 下一切片训练“嘿，苏菲”中文本地模型；替换 3 秒整段 Whisper 轮询 |
| 手势 | [MediaPipe Tasks](https://github.com/google-ai-edge/mediapipe) | Apache-2.0 | 下一切片在 React 端本地识别，不上传摄像头画面 |
| 本地 TTS | 现有 Kokoro MLX 运行时 | 依模型与代码许可证 | 保留现有低延迟中文音色，不重复引入 OVOS TTS 层 |

## 只借鉴、不直接嵌入

| 项目 | 借鉴内容 | 不直接采用的原因 |
| --- | --- | --- |
| [Agent-S](https://github.com/simular-ai/Agent-S) | OSWorld 评测、轨迹、任务分解和错误恢复 | 研究/评测框架属性更强；执行层与 Hermes + CUA 重叠 |
| [Microsoft UFO](https://github.com/microsoft/UFO) | HostAgent/AppAgent 分层、FSM/DAG 和跨设备 AIP 思路 | 稳定桌面版本聚焦 Windows，不适合作为当前 macOS 执行器 |
| [Open Interpreter](https://github.com/openinterpreter/openinterpreter) | 沙箱、桌面任务 UX、工作目录隔离 | 会引入第二套 Agent 循环、模型路由和桌面执行面 |
| [OpenHands](https://github.com/OpenHands/OpenHands) | 编码沙箱、事件流和评测方法 | 主要面向软件工程，不是通用桌面助手内核 |
| [OpenVoiceOS](https://github.com/OpenVoiceOS/ovos-core) | Skill/Intent 生态和隐私设计 | Sophie 已有实时语音、Skill、记忆和 UI，整套引入重复度高 |

禁止引入 CUA 的可选 OmniParser/Ultralytics 组合，因为可选依赖可能带来 AGPL 约束。若未来需要它，必须单独完成许可证评审。

## 产品结构

```text
语音（LiveKit + Sherpa + WakeWord） ─┐
手势（MediaPipe，本机）──────────────┼─> Sophie 意图与审批层
文字/快捷键 ────────────────────────┘          │
                                                v
                                      Hermes Agent Runtime
                                                │
                                  computer_use 单工具白名单
                                                │
                                      CUA Driver / macOS AX
                                                │
                                     应用窗口、鼠标与键盘
```

Sophie 始终是权限所有者。Hermes 只生成计划和工具请求；CUA 只执行已批准动作。屏幕内容、摄像头帧和语音默认留在本机。

## 交互约定

第一版手势只控制 Sophie，不直接控制任意应用：

- 张开手掌：唤醒或显示 Sophie；
- 握拳：立即停止当前 Agent 和语音播报；
- 竖拇指：批准当前普通桌面动作；
- 拇指向下：拒绝当前动作；
- 捏合：仅用于 Sophie 自己界面里的选择，不映射全局点击。

手势不能批准付款、合同、密码、系统权限、数据永久删除或敏感信息发送。这些动作必须由明确的页面点击完成；付款和凭据输入仍交还用户。

## 电脑控制模式

- `disabled`：Hermes 不运行；
- `shadow`：只推理，任何工具启用都会失败；
- `supervised`：只允许 `computer_use` 工具集，所有状态改变动作逐次审批；
- `primary`：保留给经过真实场景验收后的主 Runtime，不等于无限权限。

硬性禁止：无限制终端、密码输入、点击系统权限弹窗、绕过安全警告、清空废纸篓、强制删除、静默发布、静默付款和屏幕提示注入。

## 分阶段交付

1. 桌面观察：安装 CUA，完成 Accessibility/Screen Recording 授权，只读列应用和截图。
2. 受控动作：Sophie SSE 接收 Hermes 审批卡，逐次批准点击、输入和滚动，支持立即停止。
3. 语音控制：把实时语音最终转写送到 supervised Hermes；回答和进度通过现有 LiveKit/TTS 返回。
4. 手势控制：MediaPipe 本地识别五个固定手势，只操作 Sophie 的唤醒、停止和审批。
5. 场景验收：打开应用、查找邮件、整理窗口、填写不发送的草稿、跨应用复制摘要；记录成功率、P95 延迟和误操作率。
6. 小流量切换：只有在成功率、停止可靠性和审批正确率达标后，才允许用户显式选择 Hermes。

## 当前进度

- Hermes Runs API、SSE、审批和停止 Adapter 已完成；
- `supervised` 模式和 computer-use 单工具集白名单已完成；
- 受控运行、审批、停止 API 已完成；
- CUA Driver `0.19.2` 已安装，遥测已关闭；
- macOS Accessibility 和 Screen Recording 已授权，只读桌面截图探针通过；
- LiveKit 实时语音已接通 supervised Hermes，支持语音下达电脑任务；
- 精确语音口令和页面按钮均可批准/拒绝，支持“停止任务”和通话结束自动停止；
- 电脑控制默认关闭，用户必须在实时通话中显式开启；
- 专用 WakeWord 与 MediaPipe 手势属于后续独立模块切片。
