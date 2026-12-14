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
          borderRadius: 5,
          borderSkipped: false,
          maxBarThickness: 26,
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
            labels: {
              boxWidth: 10,
              boxHeight: 10,
              useBorderRadius: true,
              borderRadius: 2,
              color: '#4B5563',
              font: {
                size: 11,
                family: '"DM Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
                weight: 500,
              },
            },
          },
          tooltip: {
            backgroundColor: '#111827',
            titleColor: '#F9FAFB',
            bodyColor: '#E5E7EB',
            borderColor: '#374151',
            borderWidth: 1,
            padding: 10,
            cornerRadius: 8,
            titleFont: {
              family: '"Plus Jakarta Sans", sans-serif',
              size: 12,
              weight: 600,
            },
            bodyFont: {
              family: '"JetBrains Mono", monospace',
              size: 11,
            },
          },
        },
        scales: {
          x: {
            grid: {
              display: horizontal,
              color: '#E5E7EB',
            },
            border: { color: '#E5E7EB' },
            ticks: {
              color: '#6B7280',
              font: { family: '"JetBrains Mono", monospace', size: 11 },
            },
            ...(horizontal && maxValue !== undefined ? { min: 0, max: maxValue } : {}),
          },
          y: {
            beginAtZero: true,
            grid: {
              display: !horizontal,
              color: '#E5E7EB',
            },
            border: { color: '#E5E7EB' },
            ticks: {
              precision: 0,
              color: '#6B7280',
              font: { family: '"JetBrains Mono", monospace', size: 11 },
            },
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
