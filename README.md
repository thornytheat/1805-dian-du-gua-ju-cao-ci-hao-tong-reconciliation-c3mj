# 电镀挂具槽次耗铜对账

补铜申请按槽号对账。槽液证据冲突时不生成领用量。 工作台面向电镀车间工艺员，处理挂具领铜工单和开具补铜单。

```sh
docker compose up --build -d
docker compose exec -T app pytest -q
```

工作台 `http://localhost:18204`。按分区筛选，点选记录可展开四项实测、修订链和模型的局部响应。重算容量后导出对账 CSV，签发回执留存在本地数据卷。接口说明位于 `/docs`。

```sh
docker compose exec -T app python -m platecell.cli evidence
docker compose exec -T app python -m platecell.cli compare --capacity 0
docker compose down
```

[使用手册](docs/OPERATIONS.md) · [字段和算法](docs/SPEC.md) · [模块和陷阱](docs/DEPTH.md)
