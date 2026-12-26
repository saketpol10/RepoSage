"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Prism as SyntaxHighlighter } from "react-syntax-highlighter";
import { oneDark } from "react-syntax-highlighter/dist/esm/styles/prism";
import { Source } from "@/lib/api";

interface Props {
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
}

export default function MessageBubble({ role, content, sources }: Props) {
  if (role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[75%] bg-indigo-600/30 border border-indigo-500/30 rounded-2xl rounded-tr-sm px-4 py-2.5 text-sm">
          {content}
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="glass rounded-2xl rounded-tl-sm px-4 py-3 text-sm prose prose-invert prose-sm max-w-none
          prose-code:font-mono prose-code:text-indigo-300 prose-code:bg-white/5 prose-code:px-1 prose-code:rounded
          prose-code:font-normal prose-code:before:content-none prose-code:after:content-none
          prose-pre:p-0 prose-pre:bg-transparent [&_pre_code]:bg-transparent [&_pre_code]:p-0
          [&>:first-child]:mt-0 [&>:last-child]:mb-0">
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          components={{
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            code({ inline, className, children, ...props }: any) {
              const match = /language-(\w+)/.exec(className ?? "");
              return !inline && match ? (
                <SyntaxHighlighter
                  style={oneDark}
                  language={match[1]}
                  PreTag="div"
                  customStyle={{
                    borderRadius: "0.5rem",
                    fontSize: "0.78rem",
                    margin: "0.5rem 0",
                  }}
                  {...props}
                >
                  {String(children).replace(/\n$/, "")}
                </SyntaxHighlighter>
              ) : (
                <code className={className} {...props}>
                  {children}
                </code>
              );
            },
          }}
        >
          {content}
        </ReactMarkdown>
      </div>

      {sources && sources.length > 0 && (
        <details className="group text-xs">
          <summary className="cursor-pointer text-zinc-500 hover:text-zinc-300 transition-colors list-none flex items-center gap-1">
            <span className="group-open:rotate-90 transition-transform inline-block">▶</span>
            {sources.length} source{sources.length > 1 ? "s" : ""}
          </summary>
          <div className="mt-1.5 space-y-1 pl-3 border-l border-white/10">
            {sources.map((s, i) => (
              <div key={i} className="flex items-center gap-2 text-zinc-500">
                <span className="text-indigo-400 font-mono truncate max-w-[280px]">
                  {s.file_path}
                </span>
                <span className="shrink-0">
                  L{s.start_line}–{s.end_line}
                </span>
                <span className="shrink-0 text-zinc-600">
                  score {s.score}
                </span>
              </div>
            ))}
          </div>
        </details>
      )}
    </div>
  );
}
