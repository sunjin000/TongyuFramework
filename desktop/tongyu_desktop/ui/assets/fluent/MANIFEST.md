# 资产清单

- `MANIFEST.sha256` — `ui/assets/fluent/` 下每个 SVG 的 SHA-256（含 `legacy-superseded/`），
  用于确认移植后资产未被改动。
- 校验方式（在工程根目录执行）：

```powershell
# 逐条比对清单；任何一行报 FAILED 就说明资产被改过或丢了
$manifest = 'ui\assets\fluent\MANIFEST.sha256'
$dir = 'ui\assets\fluent'
Get-Content $manifest | ForEach-Object {
  $hash, $name = $_ -split '  ', 2
  $path = Join-Path $dir $name
  if (-not (Test-Path $path)) { "MISSING  $name" }
  elseif ((Get-FileHash $path -Algorithm SHA256).Hash -ne $hash.ToUpper()) { "CHANGED  $name" }
} | ForEach-Object { $_ }
"比对完成（无输出即全部一致）"
```

## 与源工程的一致性（交付前实测）

| 项 | 结果 |
|---|---|
| 源工程 `desktop/tongyu_desktop/ui/assets/fluent/` SVG 文件数 | 78 |
| 本包 `ui/assets/fluent/*.svg` 在用资产数 | 68 |
| 本包 `ui/assets/fluent/legacy-superseded/*.svg` 归档数 | 10 |
| 68 + 10 是否覆盖全部 78 | **是** |
| 内容与源工程逐字节相同（SHA-256 比对） | **是，0 个差异** |
| 源工程有、本包未纳入的文件 | 无 |

也就是说：**本包没有丢任何资产，也没有改动任何 path 数据**；只是把源工程里
「无人引用」的 10 个历史文件挪进 `legacy-superseded/` 归档，避免新工程继续
在同一个概念上存在两份图形。

> 说明：`MANIFEST.sha256` 由本次移植生成，源工程里原本没有这个文件；
> 它不影响任何资产内容，可以安全地一并拷进新工程，也可以不拷。
