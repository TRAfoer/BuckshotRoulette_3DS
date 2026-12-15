"""Build the optional Old 3DS timing kit. Never add the flag to release archives."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

P=Path(__file__).resolve().parent
B=P/'build'
name='3ds/BuckshotRoulette/perf.flag'
note="""3DS R35 可选性能记录

1. 将 SD 目录内的 3ds 文件夹合并复制到 SD 卡根目录。
   只添加一个空文件 /3ds/BuckshotRoulette/perf.flag。CIA 与 3DSX 通用。
   游戏本体另行安装。不要覆盖或移除已有存档。
2. 启动游戏，分别在立体关闭和满档时停留几秒，试一次满桌、选择、发放和换局。
   游戏会用约 384 KiB 普通内存暂存最近 16,384 帧，30 帧每秒时约 9 分钟。
3. 局内按 SELECT 暂停再按 B 退出，在主菜单也可按 SELECT 退出。
   正常退出后，CSV 才会写入 /3ds/BuckshotRoulette/perf-*.csv。
   等程序退出并关机后再取卡。删除 perf.flag 即可停用记录。
4. 电脑端可直接打开 CSV。也可使用 Python 3.10 或更高版本汇总。
   在 PC 目录运行 python perf_stats.py 完整的CSV文件路径
   未随包附加游戏、存档或模拟器数据，不需要联网。

interval_us 是相邻帧提交间隔，30 帧每秒的目标间隔约为 33,333 微秒。
cpu_us 是开始渲染后至提交的耗时，含同步加载。gpu_us 是设备报告的绘制时间。
最后一帧的 gpu_us 为 -1，统计自动跳过。CPU 与 GPU 可以并行，时间不应直接相加。
cmd_permille 是命令缓冲区用量，不能换算为 GPU 利用率。
linear_free 和 vram_free 的单位均为字节。按界面分组时，CHOICE 为选择，GRANT 为发放。
"""
def main():
    out=B/'R35_Performance_Kit.zip'
    with ZipFile(B/'BuckshotRoulette_R35_Old3DS_SD.zip') as z:
        assert not any(k.endswith('/perf.flag') for k in z.namelist())
    with ZipFile(out,'w',ZIP_DEFLATED) as z:
        z.writestr('README.txt',note.replace('\n','\r\n').encode('utf-8-sig'))
        z.writestr('SD/'+name,b'')
        z.write(P/'perf_stats.py','PC/perf_stats.py')
    with ZipFile(out) as z:
        assert z.testzip() is None and not z.read('SD/'+name)
        assert z.read('PC/perf_stats.py')==(P/'perf_stats.py').read_bytes()
    print(out.name,out.stat().st_size)
if __name__=='__main__':main()
