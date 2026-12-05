"use client";

import { useEffect, useRef } from "react";
import HighchartsCore from "highcharts/es-modules/masters/highcharts.src";
import HighchartsGantt from "highcharts/highcharts-gantt";
import HighchartsMaps from "highcharts/highmaps";
import HighchartsStock from "highcharts/highstock";
import "highcharts/es-modules/Series/Waterfall/WaterfallSeries";
import type HighchartsCoreTypes from "highcharts/es-modules/masters/highcharts.src";
import type { Options as GanttOptions } from "highcharts/highcharts-gantt";
import type { Options as MapsOptions } from "highcharts/highmaps";
import type { Options as StockOptions } from "highcharts/highstock";

import type { ChartArtifact } from "./types";

interface Props {
  chart: ChartArtifact;
}

type CoreOptions = HighchartsCoreTypes.Options;

export default function HighchartsChart({ chart }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const instance = createChart(container, chart);
    return () => instance.destroy();
  }, [chart]);

  return <div ref={containerRef} className="h-[420px] w-full" aria-label={chart.title} />;
}

function createChart(container: HTMLDivElement, chart: ChartArtifact) {
  switch (chart.product) {
    case "stock":
      return HighchartsStock.stockChart(container, chart.config as StockOptions);
    case "maps":
      return HighchartsMaps.mapChart(container, chart.config as MapsOptions);
    case "gantt":
      return HighchartsGantt.ganttChart(container, chart.config as GanttOptions);
    default:
      return HighchartsCore.chart(container, chart.config as CoreOptions);
  }
}
