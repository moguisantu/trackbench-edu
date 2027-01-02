# TrackBench-edu：循迹控制回归测试

**同一个弯反着走，换过的控制器还能过吗？** 用同一辆虚拟小车、同一条赛道和同一个随机种子，对比两次改动。无需开发板，也不需要公开自己的比赛代码。工具输出每次运行的分数，还可导出逐步记录检查从哪一步开始丢线。

[English](README.md) · [模型与评分（英文）](docs/model.md) · [接入自己的控制器（英文）](docs/controller.md)

![差速小车在弯道前采样，控制器只读取可观测信息，评分端另用真实位置计算偏差。](docs/assets/experiment.svg)

## 跑第一组正反向对照

在仓库根目录使用 Python 3.10 或更新版本。先在当前终端设置一次路径：Linux/macOS 输入 `export PYTHONPATH=src`，Windows PowerShell 输入 `$env:PYTHONPATH = "src"`。

也可以在虚拟环境中执行 `python -m pip install .`，安装后不必设置导入路径。使用 `python -m trackbench --version`（或已经安装的 `trackbench --version`）记录版本；遥测工具也支持 `python -m trackbench.telemetry --version`。JSON 配置应为稳定的普通文件，检测到打开期间替换时将报错。

```console
python -m trackbench run --track stadium --direction forward --controller pd --seed 7 --laps 2 --trace forward.csv
python -m trackbench run --track stadium --direction reverse --controller pd --seed 7 --laps 2 --trace reverse.csv
```

两条命令只改了方向和文件名。CSV 和 SVG 不会覆盖已有文件，重复运行请换新文件名。默认正常运行的实验即使没跑完也返回 0。自动验收时给 `run` 或 `suite` 加 `--require-completed`，任一未完赛就返回 3，同时保留 JSON 报告。先看两圈是否完成，再比用时和偏差；跑了一半就失败的“短用时”，不能当成更快的成绩。若只在一个方向丢线，打开对应 CSV，看丢线前传感器读数和左右轮指令怎样变化。

```console
python -m trackbench suite --controller pd --seed 7 --laps 2 > suite.json
```

这条命令跑三个内置赛道 × 正反两个方向。把 `pd` 改成 `p` 就能在相同条件下比较两种基线。相同种子用于复现，不代表一个种子可以验证所有情况。

## 为什么不能只看误差？

本地 Python 3.12.16 按上面的 `suite` 命令实跑：PD 基线在体育场形赛道正反向各完成两圈（各 23.76 秒），矩形也各完成两圈（各 20.88 秒）。但在正向锐角赛道，它的 P95 轴心偏差反而只有 **0.17 mm**，依然 **0 圈、45 秒超时**。原因是车停在了弯边，探头有 41.98 秒未见线，轴心却一直离线很近。

```console
python -m trackbench run --track hairpin --direction forward --controller pd --seed 7 --laps 2 --svg hairpin.svg
```

在浏览器打开 `hairpin.svg`，或[直接看这次的轨迹图](docs/assets/hairpin-seed7.svg)：灰色为名义线带，蓝色为模拟车轴中心轨迹。轨迹图只画采样后的线带和路径，不画砖缝或传感器噪声。这是仿真反例，不是实车测量。

另外可以运行 `python tests/stress_matrix.py > matrix.json`，用两组种子、两种参数和两种控制器做 [48 场双圈对照](tests/stress_matrix.py)。常规条件下 P、PD 分别完成 10/12、8/12；加扰动后变成 6/12、7/12。只换条件，排序就反过来了。[0.1.1 复现验收报告](docs/reproducible-validation.md)记录实际执行命令、环境、完赛/超时数及完整基线和候选 JSON 的一致性；这是桌面仿真结果，不是实车性能。

## 接真车数据前要分清

- **模拟轨迹**是虚拟车的逐步记录，不是实测。仿真里能读到轨迹的真实偏差，车上的控制器并不能直接知道它。
- **遥测诊断**使用[单独的 NDJSON 协议](examples/telemetry_format.md)读取日志文件或标准输入，可发现缺号、乱序、速度数据越界等问题；不会自动识别任意串口私有协议，也不会替你计算实车圈速。
- 如果要和真车比较，先记录灰度探头离轴距离、传感器顺序/极性、线宽和采样周期，再测同一弯段的正反向表现。用另一组数据复核，不要用同一组同时调参和验收。详见[实车验证指南](docs/bench-validation.md)。

日志文件路径必须指向普通文件（普通文件的符号链接也可），不要直接填串口设备或命名管道。如果确实要通过管道传入数据，请用 `-` 读取标准输入，生产端关闭后才会给出完整报告。想先验证日志工具，可运行 `python -m trackbench.telemetry examples/telemetry_synthetic.ndjson`。故意构造的 10 条样本中有 7 条被接收；另外 3 条分别是重复记录、格式错误和旧启动批次记录。

[怎么提交可复现问题](CONTRIBUTING.md) · [当前变更](CHANGELOG.md)

## 许可证与来源

项目采用 [MIT 许可证](LICENSE)。本项目初版采用了 AI 辅助开发。随附样例和赛道图均为合成数据，不包含私人日志或实车测量轨迹。
