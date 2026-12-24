import { useEffect, useRef } from "react";
import * as echarts from "echarts";
import type { Reading } from "./api";

const CHANNELS = [
  { key: "temperature_c", label: "Temperature °C", color: "#d08a4c" },
  { key: "vibration_mm_s", label: "Vibration mm/s RMS", color: "#c4b48a" },
  { key: "pressure_bar", label: "Pressure bar", color: "#7f9d8a" },
] as const;

export function SensorTraces({ readings }: { readings: Reading[] }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!ref.current) return;
    const chart = echarts.init(ref.current, undefined, { renderer: "canvas" });
    const times = readings.map((row) =>
      new Date(row.ts).toLocaleTimeString("en-US", {
        hour: "2-digit",
        minute: "2-digit",
        timeZone: "America/Chicago",
      }),
    );
    chart.setOption({
      backgroundColor: "transparent",
      animation: false,
      grid: [
        { left: 56, right: 18, top: 32, height: 92 },
        { left: 56, right: 18, top: 162, height: 92 },
        { left: 56, right: 18, top: 292, height: 92 },
      ],
      axisPointer: { link: [{ xAxisIndex: [0, 1, 2] }] },
      tooltip: { trigger: "axis" },
      xAxis: CHANNELS.map((_, index) => ({
        type: "category",
        gridIndex: index,
        data: times,
        axisLabel: { color: "#9aa39a", show: index === 2 },
        axisLine: { lineStyle: { color: "#3a433c" } },
      })),
      yAxis: CHANNELS.map((channel, index) => ({
        type: "value",
        gridIndex: index,
        scale: true,
        name: channel.label,
        nameTextStyle: { color: "#c9c2b2", fontSize: 11 },
        axisLabel: { color: "#9aa39a" },
        splitLine: { lineStyle: { color: "#2c342e" } },
      })),
      series: CHANNELS.map((channel, index) => ({
        type: "line",
        xAxisIndex: index,
        yAxisIndex: index,
        showSymbol: false,
        data: readings.map((row) => row[channel.key]),
        lineStyle: { color: channel.color, width: 1.6 },
      })),
    });
    const onResize = () => chart.resize();
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.dispose();
    };
  }, [readings]);

  return <div className="traces" ref={ref} />;
}
