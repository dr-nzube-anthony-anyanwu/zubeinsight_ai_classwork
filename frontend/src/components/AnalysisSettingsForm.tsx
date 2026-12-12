"use client";

import { useId, useState, type FormEvent } from "react";

import type { AnalysisSettings, DatasetProfile } from "@/types/analytics";

// The person chooses which column holds the amounts, the categories and the
// dates, and the currency. Nothing is guessed from column names: the agents
// never guess either, and they ask when something is unclear.
export function AnalysisSettingsForm({
  profile,
  initial,
  running,
  onRun,
}: {
  profile: DatasetProfile;
  initial: AnalysisSettings | null;
  running: boolean;
  onRun: (settings: AnalysisSettings) => void;
}) {
  const id = useId();
  const [valueColumn, setValueColumn] = useState(initial?.value_column ?? "");
  const [categoryColumn, setCategoryColumn] = useState(initial?.category_column ?? "");
  const [dateColumn, setDateColumn] = useState(initial?.date_column ?? "");
  const [currency, setCurrency] = useState(initial?.currency ?? "");
  const [duplicates, setDuplicates] = useState<"ask" | "keep" | "remove">(
    initial?.remove_duplicates === true ? "remove" : initial?.remove_duplicates === false ? "keep" : "ask",
  );

  const columns = profile.column_names;
  const typeOf = (column: string) => profile.data_types[column] ?? "";
  const isNumberColumn = (column: string) => /int|float/.test(typeOf(column));

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!valueColumn || running) return;
    onRun({
      value_column: valueColumn,
      category_column: categoryColumn || null,
      date_column: dateColumn || null,
      currency: currency.trim() || null,
      remove_duplicates: duplicates === "ask" ? null : duplicates === "remove",
    });
  }

  const selectClass =
    "mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800";

  return (
    <form
      onSubmit={handleSubmit}
      aria-labelledby={`${id}-title`}
      className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
    >
      <h2 id={`${id}-title`} className="text-lg font-semibold text-navy">
        Analysis settings
      </h2>

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label htmlFor={`${id}-value`} className="text-sm font-semibold text-navy">
            Amount column (required)
          </label>
          <select
            id={`${id}-value`}
            required
            value={valueColumn}
            onChange={(event) => setValueColumn(event.target.value)}
            className={selectClass}
          >
            <option value="">Choose a column…</option>
            {columns.map((column) => (
              <option key={column} value={column}>
                {column}
                {isNumberColumn(column) ? " (numbers)" : ""}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor={`${id}-currency`} className="text-sm font-semibold text-navy">
            Currency (optional)
          </label>
          <input
            id={`${id}-currency`}
            value={currency}
            maxLength={10}
            placeholder="e.g. NGN"
            onChange={(event) => setCurrency(event.target.value)}
            className={selectClass}
          />
        </div>

        <div>
          <label htmlFor={`${id}-category`} className="text-sm font-semibold text-navy">
            Category column (optional)
          </label>
          <select
            id={`${id}-category`}
            value={categoryColumn}
            onChange={(event) => setCategoryColumn(event.target.value)}
            className={selectClass}
          >
            <option value="">None</option>
            {columns.map((column) => (
              <option key={column} value={column}>
                {column}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor={`${id}-date`} className="text-sm font-semibold text-navy">
            Date column, YYYY-MM-DD (optional)
          </label>
          <select
            id={`${id}-date`}
            value={dateColumn}
            onChange={(event) => setDateColumn(event.target.value)}
            className={selectClass}
          >
            <option value="">None</option>
            {columns.map((column) => (
              <option key={column} value={column}>
                {column}
              </option>
            ))}
          </select>
        </div>
      </div>

      {profile.duplicate_rows > 0 ? (
        <fieldset className="space-y-2 rounded-lg border border-amber-300 bg-amber-50 p-3">
          <legend className="px-1 text-sm font-semibold text-amber-950">
            This file has {profile.duplicate_rows} fully identical duplicate row(s). What should happen to them?
          </legend>
          {(
            [
              ["ask", "Not decided yet (the backend will ask)"],
              ["keep", "Keep them"],
              ["remove", "Remove them"],
            ] as const
          ).map(([choice, label]) => (
            <label key={choice} className="flex items-center gap-2 text-sm text-slate-800">
              <input
                type="radio"
                name={`${id}-duplicates`}
                value={choice}
                checked={duplicates === choice}
                onChange={() => setDuplicates(choice)}
              />
              {label}
            </label>
          ))}
        </fieldset>
      ) : null}

      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className="btn-primary" disabled={!valueColumn || running} aria-busy={running}>
          {running ? "Running analysis…" : "Run analysis"}
        </button>
        {!valueColumn ? <p className="text-sm text-slate-600">Choose the amount column first.</p> : null}
      </div>
    </form>
  );
}
