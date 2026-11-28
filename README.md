# 冷轧辊系振动换辊裁决

振动换辊按现有工位编组，传感器与辊号冲突时交主管核对。 工作台面向冷轧产线设备主管，处理辊系换辊单和签发换辊作业。

```sh
docker compose up --build -d
docker compose exec -T app pytest -q
```

工作台 `http://localhost:18210`。按分区筛选，点选记录可展开四项实测、修订链和模型的局部响应。重算容量后导出对账 CSV，签发回执留存在本地数据卷。接口说明位于 `/docs`。

```sh
docker compose exec -T app python -m millbearing.cli evidence
docker compose exec -T app python -m millbearing.cli compare --capacity 0
docker compose down
```

[使用手册](docs/OPERATIONS.md) · [字段和算法](docs/SPEC.md) · [模块和陷阱](docs/DEPTH.md)
