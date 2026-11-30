import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, Cpu, Database, GitMerge, Scale } from 'lucide-react';
import { apiFetch } from '@/lib/api';

interface EvalResponse {
  ml_evaluation: {
    model_name: string;
    version: string;
    algorithm: string;
    is_synthetic: boolean;
    training_samples: number;
    class_labels: string[];
    metrics: {
      accuracy: number;
      macro_precision: number;
      macro_recall: number;
      macro_f1: number;
      weighted_f1: number;
      train_samples: number;
      test_samples: number;
      benchmarks: Record<string, { macro_f1: number; accuracy: number }>;
      per_class: Record<string, { precision: number; recall: number; f1_score: number; support: number }>;
    };
    confusion_matrix: number[][];
    limitations: string;
  } | null;
  nlp_methodology: { method: string; extracted_fields: string[]; uncertainty_handling: string };
  duplicate_detection_methodology: Record<string, string>;
  optimization_methodology: {
    solver: string;
    strategies_compared: string[];
    evaluation_metrics: string[];
  };
}

export function EvaluationPage() {
  const { data, isLoading } = useQuery({
    queryKey: ['project-evaluation'],
    queryFn: () => apiFetch<EvalResponse>('/intelligence/evaluation'),
  });

  if (isLoading || !data) {
    return <div className="bg-white rounded-xl border p-6 text-sm text-slate-600">Loading evaluation metrics...</div>;
  }

  const ml = data.ml_evaluation;

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-6">
        <h2 className="text-2xl font-bold text-slate-900">Technical Project Evaluation</h2>
        <p className="text-sm text-slate-600 mt-1">
          Engineering documentation, real held-out ML metrics, duplicate detection pipeline, and mathematical optimization methodology.
        </p>
      </div>

      {ml && (
        <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Cpu className="h-5 w-5 text-blue-700" />
              <h3 className="text-lg font-bold text-slate-900">
                ML Severity Model: {ml.algorithm} ({ml.version})
              </h3>
            </div>
            {ml.is_synthetic && (
              <span className="px-3 py-1 rounded-full bg-amber-100 text-amber-950 text-xs font-bold">
                SYNTHETIC TRAINING DATA ({ml.training_samples} samples)
              </span>
            )}
          </div>

          <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-950 flex items-start gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{ml.limitations}</span>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm">
            <div className="p-3 rounded-lg bg-slate-50 border">
              <div className="text-xs text-slate-500">Held-Out Accuracy</div>
              <div className="text-xl font-bold text-slate-900">{(ml.metrics.accuracy * 100).toFixed(1)}%</div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border">
              <div className="text-xs text-slate-500">Macro Precision</div>
              <div className="text-xl font-bold text-slate-900">{(ml.metrics.macro_precision * 100).toFixed(1)}%</div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border">
              <div className="text-xs text-slate-500">Macro Recall</div>
              <div className="text-xl font-bold text-slate-900">{(ml.metrics.macro_recall * 100).toFixed(1)}%</div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border">
              <div className="text-xs text-slate-500">Macro F1-Score</div>
              <div className="text-xl font-bold text-blue-700">{(ml.metrics.macro_f1 * 100).toFixed(1)}%</div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div>
              <h4 className="font-semibold text-sm text-slate-800 mb-2">Per-Class Held-Out Metrics ({ml.metrics.test_samples} test rows)</h4>
              <table className="w-full text-xs border border-slate-200">
                <thead className="bg-slate-100">
                  <tr>
                    <th className="p-2 text-left">Level</th>
                    <th className="p-2 text-right">Precision</th>
                    <th className="p-2 text-right">Recall</th>
                    <th className="p-2 text-right">F1</th>
                    <th className="p-2 text-right">Support</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {ml.class_labels.map((cls) => {
                    const row = ml.metrics.per_class[cls];
                    return (
                      <tr key={cls}>
                        <td className="p-2 font-semibold uppercase">{cls}</td>
                        <td className="p-2 text-right">{row.precision.toFixed(3)}</td>
                        <td className="p-2 text-right">{row.recall.toFixed(3)}</td>
                        <td className="p-2 text-right font-semibold">{row.f1_score.toFixed(3)}</td>
                        <td className="p-2 text-right">{row.support}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div>
              <h4 className="font-semibold text-sm text-slate-800 mb-2">Confusion Matrix (Rows=True, Cols=Predicted)</h4>
              <table className="w-full text-xs border border-slate-200">
                <thead className="bg-slate-100">
                  <tr>
                    <th className="p-2 text-left">True \ Pred</th>
                    {ml.class_labels.map((c) => (
                      <th key={c} className="p-2 text-right uppercase">{c}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {ml.confusion_matrix.map((row, idx) => (
                    <tr key={idx}>
                      <td className="p-2 font-semibold uppercase">{ml.class_labels[idx]}</td>
                      {row.map((val, cIdx) => (
                        <td
                          key={cIdx}
                          className={`p-2 text-right ${idx === cIdx ? 'bg-blue-50 font-bold text-blue-900' : ''}`}
                        >
                          {val}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-2">
          <div className="font-bold text-slate-900 flex items-center gap-2">
            <Database className="h-4 w-4 text-blue-700" />
            <span>NLP Extraction Pipeline</span>
          </div>
          <p className="text-xs text-slate-700">{data.nlp_methodology.method}</p>
          <p className="text-xs text-slate-600">{data.nlp_methodology.uncertainty_handling}</p>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-2">
          <div className="font-bold text-slate-900 flex items-center gap-2">
            <GitMerge className="h-4 w-4 text-purple-700" />
            <span>Duplicate Detection</span>
          </div>
          <p className="text-xs text-slate-700">Text: {data.duplicate_detection_methodology.text_features}</p>
          <p className="text-xs text-slate-700">Spatial: {data.duplicate_detection_methodology.spatial_metric}</p>
          <p className="text-xs text-slate-600">{data.duplicate_detection_methodology.governance}</p>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-2">
          <div className="font-bold text-slate-900 flex items-center gap-2">
            <Scale className="h-4 w-4 text-emerald-700" />
            <span>Optimization Engine</span>
          </div>
          <p className="text-xs font-semibold text-slate-800">{data.optimization_methodology.solver}</p>
          <ul className="text-xs text-slate-600 list-disc pl-4 space-y-1">
            {data.optimization_methodology.strategies_compared.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
