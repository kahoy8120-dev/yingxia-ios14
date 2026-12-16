# 移植到 iOS 14 / 16：进度与操作清单

对象：Yingxia（TVBox-iOS）1.8.53，GPL-3.0，上游 `github.com/jo32/tvbox-silicon`
目标：同一份二进制在 **iOS 14.0 – 18.x** 上可安装可运行

---

## 一、结论回顾（为什么没有别的路）

| 版本区间 | 最低 iOS |
| --- | --- |
| 1.0 – 1.1.5 | 26.0 |
| 1.2.1 – 1.7.9 | 18.0 |
| 1.7.10 起 – 1.8.53 | 17.0 |

上游自 2026-10-05 起，**从未发布过低于是 17.0 的构建**。所以只能改源码。

---

## 二、已经做完的（机械层，可直接编译验证）

### 1. 部署目标全部降到 14.0

| 文件 | 改动 |
| --- | --- |
| `project.yml` | `iOS: '17.0'` → `'14.0'` |
| `Package.swift` | `.iOS(.v17)` → `.v14` |
| `TVBox.xcodeproj/project.pbxproj` | `IPHONEOS_DEPLOYMENT_TARGET = 17.0` → `14.0`（2 处） |
| `Scripts/build-apple-*.sh` | `arm64-apple-ios17.0` → `ios14.0`、`IPHONEOS_DEPLOYMENT_TARGET=17.0` → `14.0`（9 个脚本，18 处） |

原生库都是源码编译的（`Vendor/*.xcframework` 只是符号链接），所以降版本不影响可用性，重跑脚本即可。

### 2. Observation → ObservableObject（脚本已执行）

`Tools/port/codemod_observation.py`，本次改动：

```
影响文件        174 个
@Observable 类  126 处 → ObservableObject
@ObservationIgnored 547 处 → 删除
@Bindable       30 处 → @ObservedObject
@Environment(T.self) 307 处 → @EnvironmentObject var x: T
@State 持有 ObservableObject 72 处 → @StateObject
```

脚本可重复执行，`--dry` 只统计不落盘。

### 3. CI

`.github/workflows/build-ios-unsigned.yml`：macOS runner 上编原生库 → xcodegen → xcodebuild → ad-hoc 签名 → 出 IPA。
TrollStore 不需要开发者证书，`codesign -f -s -` 就够。

---

## 三、还没做的（按顺序推进，每步都以"编译通过"为验收）

### 阶段 A：补齐注入侧（预计 0.5 天）

c 71 处 `.environment(obj)` 要改成 `.environmentObject(obj)`，否则运行期拿不到对象（编译能过，一打开就崩）。

```bash
grep -rnE "\.environment\([^\\\\]" --include="*.swift" App Sources | wc -l
```

### 阶段 B：iOS 17 专属 API（预计 3–5 天）

| API | 处数 | 改法 |
| --- | --- | --- |
| `.symbolEffect(...)` | 40 | 删掉，或换成 `.opacity` 过渡动画 |
| `ScrollPosition` | 19 | `ScrollViewReader` + `scrollTo(_:anchor:)` |
| `ContentUnavailableView` | 7 | 自建 `EmptyStateView`（图标 + 标题 + 说明） |
| `.scrollTargetBehavior` | 2 | 删除 |
| `.containerRelativeFrame` | 3 | `GeometryReader` 手算 |

另外 47 处 `#available(iOS 18)` 分支要保留 `#available` 但把 `else` 分支补全。

### 阶段 C：@Published 语义（预计 3–5 天）

最重要、也最容易漏的一步：**迁移后所有 `var` 都不再自动通知界面**。
`ObservableObject` 只认 `@Published`。现在编译能过、界面不刷新。

判定标准：这个属性变了，界面要跟着变吗？要，就加 `@Published`。
`let`、计算属性、`private` 中间变量不加。

```bash
# 找出候选：类体里的存储属性
grep -rnE "^\s+(public |internal )?(private\(set\) )?var " Sources/TVCore --include="*.swift" | wc -l
```

### 阶段 D：iOS 15 / 16 才有的 SwiftUI（仅 iOS 14 需要，预计 1–2 周）

`NavigationStack`（→`NavigationView`）、`Grid`、`AsyncImage`、`ShareLink`、`.task`、`.refreshable`、`LabeledContent`、`presentationDetents`（30 处）、`NavigationSplitView`（5 处）。

**建议策略**：先只做 A–C，把包出到 iOS 16 验证。iOS 14 单独开分支（`ios14` 在 `ios16` 之上继续降），不要混在一起改。

### 阶段 E：运行时依赖

- `MLX`（KokoroMLX）要求 iOS 17+，iOS 14 构建需要条件排除
- 内嵌 JVM / Python / Node 三个运行时，需各自确认能否在 14 上加载
- 播放链路（MPV + libass + FFmpeg）在 14 上的实际表现必须实机验证

---

## 四、怎么跑第一次编译

1. 把本目录推到你的 GitHub 仓库（公开）
2. 建分支 `ios14` 并 push
3. Actions 里手动触发 `Build unsigned IPA (iOS 14+)`
4. 先看"编译失败时汇总错误"那一步的输出——它会按次数和文件给出错误排行
5. 把那段日志贴回来，我按它继续改

首次跑大概率失败，这是预期的：阶段 A–C 本来就是靠编译器一条条指出来。

---

## 五、风险提示

- **工作量**：31.1 万行、1124 个 Swift 文件，A–C 乐观 1–2 周，加 D 至少一个月
- **iOS 14 可能不可行**：SwiftUI 在 14 上缺的东西太多，MPV 链路也没有验证过。**建议先把 16 跑通再决定 14**
- **GPL-3.0**：自己改自己用没问题，分发必须公开源码
- **上游会持续前进**：每次 `git pull` 都要重跑 codemod，冲突会累积。建议尽早把改动固化成自己的分支
