import { useEffect, useRef } from 'react';
import {
  BarController,
  BarElement,
  CategoryScale,
  Chart,
  Legend,
  LinearScale,
  Tooltip,
} from 'chart.js';

Chart.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip, Legend);

interface AttendanceChartProps {
  labels: string[];
  datasets: Array<{
    label: string;
    data: number[];
    backgroundColor: string;
  }>;
  horizontal?: boolean;
  maxValue?: number;
}

export function AttendanceChart({ labels, datasets, horizontal = false, maxValue }: AttendanceChartProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const chartRef = useRef<Chart | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    if (chartRef.current) {
      chartRef.current.destroy();
    }

    chartRef.current = new Chart(canvas, {
      type: 'bar',
      data: {
        labels,
        datasets: datasets.map((ds) => ({
          ...ds,
          borderRadius: 4,
          maxBarThickness: 28,
        })),
      },
      options: {
        indexAxis: horizontal ? 'y' : 'x',
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            position: 'top',
            align: 'end',
            labels: { boxWidth: 10, font: { size: 11 } },
          },
        },
        scales: {
          x: {
            grid: { display: horizontal },
            ...(horizontal && maxValue !== undefined ? { min: 0, max: maxValue } : {}),
          },
          y: {
            beginAtZero: true,
            ticks: { precision: 0 },
            ...(!horizontal && maxValue !== undefined ? { min: 0, max: maxValue } : {}),
          },
        },
      },
    });

    return () => {
      chartRef.current?.destroy();
    };
  }, [labels, datasets, horizontal, maxValue]);

  return (
    <div className="relative h-60 w-full">
      <canvas ref={canvasRef} />
    </div>
  );
}
