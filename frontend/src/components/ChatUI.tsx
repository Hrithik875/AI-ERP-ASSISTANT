"use client";

import { useState, useRef, useEffect, useImperativeHandle, forwardRef, FormEvent, useCallback } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Send, Square, Bot, User, Loader2, Trash2, Paperclip, CheckCircle2, XCircle, Volume2, VolumeX } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { cn } from "@/lib/utils";
import { ChatMessage, sendChatMessage, streamChatMessage, uploadDocument, synthesizeSpeech } from "@/lib/api";
import StatusPanel from "@/components/StatusPanel";

// ── Speech Button (per-message TTS playback) ─────────────────────────────────
function SpeechButton({ content }: { content: string }) {
  const [ttsState, setTtsState] = useState<"idle" | "loading" | "playing">("idle");
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const objectUrlRef = useRef<string | null>(null);

  const handleClick = useCallback(async () => {
    // If already playing → stop
    if (ttsState === "playing") {
      audioRef.current?.pause();
      audioRef.current = null;
      if (objectUrlRef.current) {
        URL.revokeObjectURL(objectUrlRef.current);
        objectUrlRef.current = null;
      }
      setTtsState("idle");
      return;
    }

    // If loading → ignore double-click
    if (ttsState === "loading") return;

    setTtsState("loading");
    try {
      const blob = await synthesizeSpeech(content);
      if (!blob) {
        setTtsState("idle");
        return;
      }
      const url = URL.createObjectURL(blob);
      objectUrlRef.current = url;
      const audio = new Audio(url);
      audioRef.current = audio;
      audio.onended = () => {
        URL.revokeObjectURL(url);
        objectUrlRef.current = null;
        audioRef.current = null;
        setTtsState("idle");
      };
      audio.onerror = () => {
        URL.revokeObjectURL(url);
        objectUrlRef.current = null;
        audioRef.current = null;
        setTtsState("idle");
      };
      await audio.play();
      setTtsState("playing");
    } catch {
      setTtsState("idle");
    }
  }, [content, ttsState]);

  return (
    <button
      onClick={handleClick}
      title={ttsState === "playing" ? "Stop speaking" : "Read aloud"}
      className={cn(
        "inline-flex items-center gap-1 mt-2 px-2 py-1 rounded-md text-[10px] font-medium transition-colors",
        ttsState === "playing"
          ? "bg-primary/15 text-primary hover:bg-primary/25"
          : "bg-accent/60 text-muted-foreground hover:text-foreground hover:bg-accent"
      )}
    >
      {ttsState === "loading" ? (
        <Loader2 className="h-3 w-3 animate-spin" />
      ) : ttsState === "playing" ? (
        <VolumeX className="h-3 w-3" />
      ) : (
        <Volume2 className="h-3 w-3" />
      )}
      {ttsState === "loading" ? "Loading…" : ttsState === "playing" ? "Stop" : "Listen"}
    </button>
  );
}

export interface ChatUIHandle {
  addTranscript: (text: string, response: string) => void;
}

interface ChatUIProps {
  initialMessages?: ChatMessage[];
  bottomSlot?: React.ReactNode;
}

const ChatUI = forwardRef<ChatUIHandle, ChatUIProps>(function ChatUI(
  { initialMessages = [], bottomSlot },
  ref
) {
  const [messages, setMessages] = useState<ChatMessage[]>(initialMessages);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [uploadStatus, setUploadStatus] = useState<{ type: "uploading" | "success" | "error"; name?: string } | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const activeAiIdRef = useRef<string | null>(null);

  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTo({
        top: scrollRef.current.scrollHeight,
        behavior: "smooth",
      });
    }
  }, [messages]);

  // Load persistently stored session history to prevent navigation destruction
  useEffect(() => {
    const savedSession = localStorage.getItem("erp_chat_history");
    if (savedSession) {
      try {
        const parsed = JSON.parse(savedSession);
        parsed.forEach((m: any) => m.timestamp = new Date(m.timestamp));
        setMessages(parsed);
      } catch (e) {}
    }
  }, []);

  // Save history on changes
  useEffect(() => {
    if (messages.length > 0) {
      localStorage.setItem("erp_chat_history", JSON.stringify(messages));
    }
  }, [messages]);

  useImperativeHandle(ref, () => ({
    addTranscript(text: string, response: string) {
      const userMsg: ChatMessage = {
        id: Date.now().toString(),
        role: "user",
        content: text,
        timestamp: new Date(),
      };
      const aiMsg: ChatMessage = {
        id: (Date.now() + 1).toString(),
        role: "assistant",
        content: response,
        timestamp: new Date(),
      };
      setMessages((prev) => [...prev, userMsg, aiMsg]);
    },
  }));

  const handleClearChat = () => {
    setMessages([]);
    localStorage.removeItem("erp_chat_history");
  };

  const handleFileUpload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    const file = files[0];
    setUploadStatus({ type: "uploading", name: file.name });
    try {
      await uploadDocument(file);
      setUploadStatus({ type: "success", name: file.name });
      setTimeout(() => setUploadStatus(null), 4000);
    } catch {
      setUploadStatus({ type: "error", name: file.name });
      setTimeout(() => setUploadStatus(null), 5000);
    }
    // Reset file input so the same file can be re-selected
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  // Maximum conversation history turns sent to backend to balance context & token budget
  const MAX_HISTORY_TURNS = 4;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!input.trim() || isLoading) return;

    const userMsg: ChatMessage = {
      id: Date.now().toString(),
      role: "user",
      content: input.trim(),
      timestamp: new Date(),
    };

    const tempAiId = (Date.now() + 1).toString();
    const tempAiMsg: ChatMessage = {
      id: tempAiId,
      role: "assistant",
      content: "",
      timestamp: new Date(),
    };

    // Extract bounded prior history (up to last MAX_HISTORY_TURNS messages)
    const history = messages.slice(-MAX_HISTORY_TURNS).map((m) => ({
      role: m.role,
      content: m.content,
    }));

    setMessages((prev) => [...prev, userMsg, tempAiMsg]);
    setInput("");
    setIsLoading(true);
    activeAiIdRef.current = tempAiId;

    abortControllerRef.current?.abort();
    abortControllerRef.current = streamChatMessage(
      userMsg.content,
      history,
      (token) => {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === tempAiId ? { ...m, content: m.content + token } : m
          )
        );
      },
      (finalMsg) => {
        abortControllerRef.current = null;
        activeAiIdRef.current = null;
        setMessages((prev) =>
          prev.map((m) =>
            m.id === tempAiId
              ? {
                  ...m,
                  ...finalMsg,
                  content: m.content || finalMsg.content,
                }
              : m
          )
        );
        setIsLoading(false);
        inputRef.current?.focus();
      },
      (err) => {
        abortControllerRef.current = null;
        activeAiIdRef.current = null;
        setMessages((prev) =>
          prev.map((m) =>
            m.id === tempAiId
              ? {
                  ...m,
                  content:
                    m.content ||
                    "Sorry, I encountered an error communicating with the assistant. Please try again.",
                }
              : m
          )
        );
        setIsLoading(false);
        inputRef.current?.focus();
      }
    );
  };

  const handleStop = () => {
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    const targetId = activeAiIdRef.current;
    activeAiIdRef.current = null;

    if (targetId) {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === targetId
            ? {
                ...m,
                content: m.content
                  ? `${m.content}\n\n*(Stopped)*`
                  : "*(Processing stopped by user)*",
              }
            : m
        )
      );
    }
    setIsLoading(false);
    inputRef.current?.focus();
  };

  return (
    <div className="relative flex flex-col h-full w-full overflow-hidden">
      {/* Top Observability Bar */}
      <div className="flex items-center justify-between px-4 py-2 border-b border-border/40 bg-card/30 backdrop-blur-sm z-20">
        <div className="flex items-center gap-2">
          <span className="flex h-2 w-2 rounded-full bg-primary animate-pulse" />
          <span className="text-xs font-medium text-muted-foreground">AI ERP Assistant</span>
        </div>
        <StatusPanel />
      </div>

      {/* Messages */}
      <div
        ref={scrollRef}
        className="flex-1 overflow-y-auto min-h-0 px-4 py-6 space-y-4 overscroll-contain"
      >
        {messages.length === 0 && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="flex flex-col items-center justify-center h-full text-center py-20"
          >
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-accent mb-4">
              <Bot className="h-7 w-7 text-muted-foreground" />
            </div>
            <h3 className="text-lg font-semibold mb-1">Start a conversation</h3>
            <p className="text-sm text-muted-foreground max-w-sm">
              Ask me anything about your ERP data — attendance, grades, schedules, and more.
            </p>
          </motion.div>
        )}

        <AnimatePresence initial={false}>
          {messages.map((msg, i) => (
            <motion.div
              key={msg.id}
              initial={{ opacity: 0, y: 12, scale: 0.97 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              transition={{ duration: 0.3, delay: i === messages.length - 1 ? 0.1 : 0 }}
              className={cn(
                "flex gap-3",
                msg.role === "user" ? "justify-end" : "justify-start"
              )}
            >
              {msg.role === "assistant" && (
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-accent mt-0.5">
                  <Bot className="h-4 w-4" />
                </div>
              )}
              <div
                className={cn(
                  "max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed break-words overflow-hidden",
                  msg.role === "user"
                    ? "bg-foreground text-background rounded-br-md"
                    : "bg-card border border-border rounded-bl-md"
                )}
              >
                {msg.role === "user" ? (
                  <p className="whitespace-pre-wrap">{msg.content}</p>
                ) : (
                  <div className="markdown-content space-y-2">
                    <ReactMarkdown
                      remarkPlugins={[remarkGfm]}
                      components={{
                        table: ({node, ...props}) => (
                          <div className="overflow-x-auto my-3 w-full rounded-md border border-border">
                            <table className="w-full text-sm text-left border-collapse" {...props} />
                          </div>
                        ),
                        thead: ({node, ...props}) => <thead className="text-xs uppercase bg-accent/50 text-muted-foreground border-b border-border" {...props} />,
                        th: ({node, ...props}) => <th className="px-4 py-2 border-r border-border last:border-r-0 font-semibold whitespace-nowrap" {...props} />,
                        tbody: ({node, ...props}) => <tbody className="divide-y divide-border" {...props} />,
                        tr: ({node, ...props}) => <tr className="hover:bg-accent/10 transition-colors" {...props} />,
                        td: ({node, ...props}) => <td className="px-4 py-2 border-r border-border last:border-r-0 whitespace-nowrap" {...props} />,
                        p: ({node, ...props}) => <p className="mb-2 last:mb-0 whitespace-pre-wrap" {...props} />,
                        strong: ({node, ...props}) => <strong className="font-bold text-foreground" {...props} />,
                        ul: ({node, ...props}) => <ul className="list-disc pl-5 mb-2 space-y-1" {...props} />,
                        ol: ({node, ...props}) => <ol className="list-decimal pl-5 mb-2 space-y-1" {...props} />,
                        li: ({node, ...props}) => <li {...props} />,
                        a: ({node, ...props}) => <a className="text-primary hover:underline underline-offset-4" {...props} />,
                        code: ({node, ...props}) => (
                          <code className="bg-accent/50 text-foreground px-1.5 py-0.5 rounded text-[13px] font-mono border border-border/50" {...props} />
                        )
                      }}
                    >
                      {msg.content}
                    </ReactMarkdown>
                  </div>
                )}
                {msg.role === "assistant" && (msg.tool_used || (msg.sources && msg.sources.length > 0)) && (
                  <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-border/40 mt-2">
                    {msg.tool_used && (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-primary/10 text-primary text-[10px] font-mono font-medium">
                        Tool: {msg.tool_used}
                      </span>
                    )}
                    {msg.sources && msg.sources.length > 0 && (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-purple-500/10 text-purple-600 dark:text-purple-400 text-[10px] font-mono">
                        Sources: {msg.sources.map(s => s.filename + (s.page ? ` (p.${s.page})` : '')).join(", ")}
                      </span>
                    )}
                  </div>
                )}
                <p
                  suppressHydrationWarning
                  className={cn(
                    "mt-1.5 text-[10px]",
                    msg.role === "user"
                      ? "text-background/50"
                      : "text-muted-foreground"
                  )}
                >
                  {msg.timestamp.toLocaleTimeString([], {
                    hour: "2-digit",
                    minute: "2-digit",
                  })}
                </p>
                {msg.role === "assistant" && msg.content && (
                  <SpeechButton content={msg.content} />
                )}
              </div>
              {msg.role === "user" && (
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-foreground text-background mt-0.5">
                  <User className="h-4 w-4" />
                </div>
              )}
            </motion.div>
          ))}
        </AnimatePresence>

        {/* Typing Indicator */}
        <AnimatePresence>
          {isLoading && (
            <motion.div
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              className="flex gap-3"
            >
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-accent">
                <Bot className="h-4 w-4" />
              </div>
              <div className="flex items-center gap-1 rounded-2xl bg-card border border-border px-4 py-3 rounded-bl-md">
                <motion.div
                  animate={{ opacity: [0.4, 1, 0.4] }}
                  transition={{ duration: 1.2, repeat: Infinity, delay: 0 }}
                  className="h-2 w-2 rounded-full bg-muted-foreground"
                />
                <motion.div
                  animate={{ opacity: [0.4, 1, 0.4] }}
                  transition={{ duration: 1.2, repeat: Infinity, delay: 0.2 }}
                  className="h-2 w-2 rounded-full bg-muted-foreground"
                />
                <motion.div
                  animate={{ opacity: [0.4, 1, 0.4] }}
                  transition={{ duration: 1.2, repeat: Infinity, delay: 0.4 }}
                  className="h-2 w-2 rounded-full bg-muted-foreground"
                />
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* Input */}
      <div className="border-t border-border bg-background pt-2 z-10 flex flex-col">
        {/* Upload status toast */}
        <AnimatePresence>
          {uploadStatus && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              className="mx-4 mb-2 overflow-hidden"
            >
              <div
                className={cn(
                  "flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-medium",
                  uploadStatus.type === "uploading" && "bg-blue-500/10 text-blue-600 dark:text-blue-400",
                  uploadStatus.type === "success" && "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400",
                  uploadStatus.type === "error" && "bg-red-500/10 text-red-600 dark:text-red-400"
                )}
              >
                {uploadStatus.type === "uploading" && <Loader2 className="h-3.5 w-3.5 animate-spin shrink-0" />}
                {uploadStatus.type === "success" && <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />}
                {uploadStatus.type === "error" && <XCircle className="h-3.5 w-3.5 shrink-0" />}
                <span className="truncate">
                  {uploadStatus.type === "uploading" && `Uploading ${uploadStatus.name}…`}
                  {uploadStatus.type === "success" && `${uploadStatus.name} uploaded & ready for queries`}
                  {uploadStatus.type === "error" && `Failed to upload ${uploadStatus.name}`}
                </span>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {bottomSlot}
        <div className="p-4 pt-2">
          {/* Hidden file input */}
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.docx,.txt,.md"
            className="hidden"
            onChange={(e) => handleFileUpload(e.target.files)}
          />
          <form onSubmit={handleSubmit} className="flex items-center gap-2" suppressHydrationWarning>
            <button
              type="button"
              onClick={handleClearChat}
              className="flex h-11 w-11 items-center justify-center rounded-xl bg-accent text-muted-foreground hover:text-red-500 hover:bg-red-500/10 transition-colors shrink-0"
              title="Clear Chat"
            >
              <Trash2 className="h-5 w-5" />
            </button>
            {/* Upload document button */}
            <motion.button
              type="button"
              whileHover={{ scale: 1.05 }}
              whileTap={{ scale: 0.95 }}
              onClick={() => fileInputRef.current?.click()}
              disabled={uploadStatus?.type === "uploading"}
              className="flex h-11 w-11 items-center justify-center rounded-xl bg-accent text-muted-foreground hover:text-primary hover:bg-primary/10 transition-colors shrink-0 disabled:opacity-40"
              title="Upload document for Q&A (PDF, DOCX, TXT)"
            >
              {uploadStatus?.type === "uploading" ? (
                <Loader2 className="h-5 w-5 animate-spin" />
              ) : (
                <Paperclip className="h-5 w-5" />
              )}
            </motion.button>
            <input
              suppressHydrationWarning
              ref={inputRef}
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Type your query…"
              disabled={isLoading}
              className="flex-1 bg-accent rounded-xl px-4 py-3 text-sm text-foreground placeholder:text-muted-foreground outline-none border border-transparent focus:border-border transition-colors duration-200 disabled:opacity-50"
            />
            {isLoading ? (
              <motion.button
                suppressHydrationWarning
                whileHover={{ scale: 1.05 }}
                whileTap={{ scale: 0.95 }}
                type="button"
                onClick={handleStop}
                title="Stop processing"
                className="flex h-11 w-11 items-center justify-center rounded-xl bg-red-500 text-white hover:bg-red-600 transition-colors shrink-0"
              >
                <Square className="h-4 w-4 fill-current" />
              </motion.button>
            ) : (
              <motion.button
                suppressHydrationWarning
                whileHover={{ scale: 1.05 }}
                whileTap={{ scale: 0.95 }}
                type="submit"
                disabled={!input.trim()}
                title="Send message"
                className="flex h-11 w-11 items-center justify-center rounded-xl bg-foreground text-background transition-opacity disabled:opacity-30 shrink-0"
              >
                <Send className="h-4 w-4" />
              </motion.button>
            )}
          </form>
        </div>
      </div>
    </div>
  );
});

export default ChatUI;
