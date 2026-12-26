import Link from "next/link";
import { Repo } from "@/lib/api";

const statusColors: Record<string, string> = {
  pending:  "text-yellow-400 bg-yellow-400/10",
  indexing: "text-blue-400 bg-blue-400/10",
  indexed:  "text-emerald-400 bg-emerald-400/10",
  failed:   "text-red-400 bg-red-400/10",
};

const statusLabel: Record<string, string> = {
  pending:  "Pending",
  indexing: "Indexing…",
  indexed:  "Ready",
  failed:   "Failed",
};

interface Props {
  repo: Repo;
  onDelete: (id: number) => void;
}

export default function RepoCard({ repo, onDelete }: Props) {
  const isReady = repo.status === "indexed";

  return (
    <div className="glass rounded-xl p-5 flex flex-col gap-3 hover:border-white/20 transition-colors">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="font-semibold truncate">{repo.name}</h3>
          {repo.description && (
            <p className="text-xs text-zinc-400 mt-0.5 truncate">{repo.description}</p>
          )}
        </div>
        <span className={`shrink-0 text-xs px-2 py-0.5 rounded-full font-medium ${statusColors[repo.status]}`}>
          {statusLabel[repo.status]}
        </span>
      </div>

      {repo.github_url && (
        <a
          href={repo.github_url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-xs text-zinc-500 hover:text-zinc-300 truncate transition-colors"
        >
          {repo.github_url.replace("https://github.com/", "github.com/")}
        </a>
      )}

      {isReady && (
        <div className="flex items-center gap-3 text-xs text-zinc-500">
          <span>{repo.file_count} files</span>
          <span>·</span>
          <span>{repo.chunk_count.toLocaleString()} chunks</span>
        </div>
      )}

      {repo.status === "failed" && (
        <p className="text-xs text-zinc-500">
          Indexing failed. Very large repos can exceed the 5-minute limit; delete this and try again or pick a smaller repo.
        </p>
      )}

      <div className="flex gap-2 mt-auto pt-1">
        {isReady ? (
          <Link
            href={`/repo/${repo.id}`}
            className="flex-1 text-center bg-indigo-600 hover:bg-indigo-500 transition-colors rounded-lg px-3 py-1.5 text-xs font-medium"
          >
            Open Chat
          </Link>
        ) : (
          <span className="flex-1 text-center bg-white/5 rounded-lg px-3 py-1.5 text-xs text-zinc-500 cursor-not-allowed">
            Open Chat
          </span>
        )}
        {!repo.is_example && (
          <button
            onClick={() => onDelete(repo.id)}
            className="px-3 py-1.5 rounded-lg bg-white/5 hover:bg-red-500/20 hover:text-red-400 text-xs transition-colors"
          >
            Delete
          </button>
        )}
      </div>
    </div>
  );
}
