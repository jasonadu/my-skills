# 播放引擎规范：为什么不能每句 `new Audio()`

## 问题现场

第一版实现：点「朗读」时按句循环，每次都 `new Audio(url)` 然后 `play()`。
桌面浏览器（Chromium）连播完全正常，**手机上一句话读完就停**。

排查结论：这不是代码逻辑错，而是**自动播放策略**。

- iOS WKWebView 默认 `mediaPlaybackRequiresUserAction = true`；
- 安卓 WebView / Chrome 也只在一次用户手势内放行**有限**的播放。

第一次 `play()` 发生在 click 回调里，属于用户手势，被放行；
第二句由 `ended` 事件触发，**脱离了手势上下文**，且是全新的 media element，
于是被静默拒绝（`NotAllowedError`），链就断在第一句。

## 正确架构：一个 AudioContext，解码后排队播放

```
click(data-say)
   └─ playSeq(par, follow, el)
        ├─ stopAll()                       // token++ 作废旧任务
        ├─ ensureCtx()                     // 手势内同步创建/恢复上下文
        └─ for 每句：
             getBuffer(url)                // fetch → decodeAudioData（缓存）
             playBuffer(buf)               // createBufferSource，resolve 于 onended
             sleep(gap, token)             // 句间留白，可被新点击打断
```

要点：

1. **手势内创建上下文**：`ensureCtx()` 必须在 click 同步阶段跑，之后 Schedule 都归它管，
   不再触发新的自动播放检查。
2. **缓存解码结果**：`Map<url, AudioBuffer>`，同一句重复播放零延迟。
3. **预取下一句**：当前句播放时并行 `getBuffer(next)`，句间几乎无缝。
4. **token 取消**：任何新点击 `token++`，旧循环在每个 await 后检查 `t !== token` 立即退出，
   避免两段声音叠播。
5. **`src.stop()` 会触发 `onended`**，所以 Promise 一定 resolve，不会卡死。

## 句间留白

```js
const gap = follow ? Math.min(3400, Math.max(900, sentence.length * 48)) : 220;
```

- 朗读：220ms，接近自然停顿；
- 跟读：按句长比例留白，短句不少于 0.9s，长句最多 3.4s，够学生复述一遍。

## 三级兜底

| 层级 | 触发条件 | 行为 |
|---|---|---|
| ① Web Audio | 正常在线 http(s) | 解码 + 连播 |
| ② 单元素 `<audio>` | `file://` 打开（fetch 不可用）、或解码失败、或浏览器无 AudioContext | 复用**同一个** audio 元素逐句换 `src`，链式 `onended` |
| ③ `speechSynthesis` | 音频全挂（网络全断） | 系统美音女声，rate 0.9 |

第②级必须复用同一个元素——每句新建元素会重新踩第①级那个坑。

```js
const CAN_DECODE = !!AC && location.protocol !== 'file:';
```

## 已踩过的坑

| 现象 | 根因 | 解法 |
|---|---|---|
| 只读第一句 | 每句新建 Audio 元素，后续脱离手势 | AudioContext 连播 |
| 双击按钮两段声音重叠 | 旧链未取消 | token 机制 + 全局 stopAll |
| 点了没反应但无报错 | 上下文处于 suspended，未 resume | `ensureCtx()` 内 `resume()` |
| 单词能读、整段不能读 | 用的是第三方词典 TTS 直链，只支持词条 | 自己预生成 mp3 |
| `fetch` 失败（本地打开） | `file://` 不允许 XHR/fetch | 检测协议走 legacy 链 |
| 手机 Safari 长句被截断 | 单句音频过长 + 抢占 | 按句切分，单句 ≤ 6s 为宜 |

## 验收方法

用 Playwright 点「朗读」，数资源请求条数，应等于该段句数（不是 1）：

```python
pg.click('.act-btn.read'); pg.wait_for_timeout(20000)
print(pg.evaluate("performance.getEntriesByType('resource')"
                  ".filter(e=>e.name.includes('stream/download')).length"))
```

再切「跟读」，确认按钮保持 `.playing` 态直到整段结束。
