## 规范

- 项目以python -m 执行模块化执行，所以里面的依赖引用，请`import voyo.db.xx` 这种方式，而不是`import .db.xx`.
- 项目uv构建，启动python 使用uv，如`uv run python -m aa.bb`


## node.js

不需要编译ts， 新版的node.js 支持ts, 可直接运行。

## 测试

禁止mock!

## 安全

- 禁止在代码、文档、配置中硬编码 api_key / token 等密钥；密钥只放环境变量或被 .gitignore 忽略的文件（如 `test/.env`）。
- 提交前确认 `git diff` 中不含任何密钥。

## 构建项目文档

查看 `voyolibmcp/guide.md`

## 发布

- 版本号只在 `pyproject.toml` 修改，改完执行 `uv lock` 同步 `uv.lock`
- 新增功能升 minor，修复 bug 升 patch
- tag 与版本号保持一致，如 `v0.3.0`
- 推送 tag 到 GitHub，GitHub Actions 自动构建并发布 PyPI：

```bash
git tag v0.3.1
git push origin v0.3.1
```