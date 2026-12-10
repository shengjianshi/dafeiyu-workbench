# 代码签名策略

## 范围

本策略覆盖本仓库 `release` 标签下发布的 Windows 构建产物：
`FatFishWorkbench-win64.zip`（onedir 包）及其中的 `FatFishWorkbench.exe`。

## 签名提供方

签名由 [SignPath Foundation](https://signpath.org/) 提供，通过
[SignPath.io](https://about.signpath.io/) 的开源项目免费计划签发。
证书由 SignPath Foundation 持有，用于担保"该二进制由本仓库的 CI 构建"。

## 构建与签名流程

1. 推送 `v*` 标签或手动触发 GitHub Actions（`.github/workflows/build.yml`）
2. `windows-latest` 运行器上，从本仓库的提交构建 onedir 包
   （`python -m PyInstaller FatFishWorkbench-dir.spec`）
3. 未签名的产物作为 artifact 上传
4. SignPath 的签名请求由 CI 提交，签名在其受控环境中完成
5. 签名后的产物回填到 Release

构建所需依赖固定版本（PyQt5 5.15.11、PyInstaller 6.22.3），
不引入仓库外代码。

## 哪些文件会被签名

- `FatFishWorkbench.exe`（主程序）
- 未包含在 zip 内的中间产物不签名

## 审批

签名请求由仓库维护者（Pal-AI-Lab 之外的本项目维护者）在 CI 中发起；
本仓库只有一个维护者，无第三方发布权。

## 许可一致性

- 本仓库代码：GPL-3.0
- 形象素材：原设「溟月」（上善无形）/ 二创 ZipZipPipe / DeepSeek 商标（见 `THIRD_PARTY_NOTICES.md`）
- 仓库内无专有代码，符合 SignPath Foundation 的 OSS 条件

## 备注

在签名接入之前，Release 中的二进制未签名，Windows SmartScreen 可能提示
"未知发布者"；用户可右键文件 → 属性 → 勾选"解除锁定"后运行。
