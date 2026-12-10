# 发版流程

本项目通过 GitHub Actions 构建并发布，**不手工上传产物**。

## 日常开发

```bash
git status
git add <files>
git commit -m "feat: 描述"
git push
```

提交信息使用 `<type>: <描述>`，type 取 `feat / fix / docs / ci / refactor / test / perf`。

## 发布

```bash
git tag -a v0.6.0 -m "v0.6.0: 一句话说明"
git push origin v0.6.0
```

推送 tag 后，`.github/workflows/build.yml` 会：

1. 在 `windows-latest` 上安装固定版本依赖
   （Python 3.8 / PyQt5 5.15.11 / PyInstaller 6.22.3）
2. 用 `FatFishWorkbench-dir.spec` 构建 onedir 包（含瘦身：去掉 devtools 与多余语言包）
3. 打成 `FatFishWorkbench-win64.zip`
4. 以 tag 名为版本号创建 GitHub Release，附带说明与 zip

构建约 3 分钟。若失败，检查 Actions 日志；常见原因是依赖版本不可用或
`GITHUB_TOKEN` 缺少 `contents: write`（workflow 里已声明 `permissions`）。

## 签名

签名尚未接入。接入后，workflow 中 "Submit signing request" 步骤会取代直接上传，
签名由 SignPath Foundation 在 CI 中完成；变量与密钥见 `docs/CODE-SIGNING-POLICY.md`。

## 本地验证

```bash
python fatfish_app.py                      # 直接跑

# 验证打包：产物必须放到仓库外，别在 gh-repo 里留 dist/ 和 build/
python -m PyInstaller --noconfirm --clean \
  --distpath ../artifacts/dist --workpath ../artifacts/build \
  FatFishWorkbench-dir.spec
```

打包产物在 `artifacts/dist/FatFishWorkbench/`，整个目录一起分发；单文件版
（`FatFishWorkbench.spec`）启动需解包，仅便携场景使用。
