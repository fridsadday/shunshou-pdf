# 录屏素材

| 文件 | 内容 | 时长 | 规格 |
|---|---|---|---|
| `demo-watermark.webm` | 网页端「加水印」完整流程录屏（原片） | 9.5 秒 | 1280x630，25fps |
| `demo-watermark.mp4` | 同上，转成剪辑软件好导入的 mp4 | 9.5 秒 | H.264 |

## 这一条录了什么（按时间）

1. 打开展页（0~1.5s）
2. 左侧点「加水印」（1.5~3s）
3. 选文件 → 选中 `_demo_合同.pdf`（3~4.5s）
4. 点「开始处理」（4.5~7s）
5. 出现「处理结果 + 文件 3KB + 下载结果」（7~9.5s）

## 怎么重录

```bash
cd D:\deepseek工作区\shunshou-pdf
python -m app.web --port 8123
```

然后用 ego-browser 的 `page.screencast.start({path:'…webm'})` 起录，
动作必须在**同一次脚本调用**里做完再 `stop()`（跨调用会被提前收尾，只剩 1 秒）。
