import * as cp from "child_process";
import * as vscode from "vscode";
import { LlmConfig } from "../config";

/**
 * Outbound LLM interface. All internal components call `complete(prompt)` and
 * the provider config decides how it is resolved. Falls back gracefully to the
 * `none` provider when a configured provider is unavailable.
 *
 * Providers:
 *  - none               deterministic, returns the empty string (callers apply defaults)
 *  - local              OpenAI-compatible HTTP endpoint (Ollama, LM Studio, vLLM)
 *  - copilot            vscode.lm LanguageModelChat API (runtime-guarded)
 *  - coding-tool-bridge shell-delegate: runs a CLI, prompt on stdin, reads stdout
 */
export interface LLMClient {
  readonly provider: string;
  complete(prompt: string): Promise<string>;
}

export function createLlmClient(config: LlmConfig): LLMClient {
  switch (config.provider) {
    case "local":
      return new LocalLlmClient(config.localEndpoint, config.model);
    case "copilot":
      return new CopilotLlmClient(config.model);
    case "coding-tool-bridge":
      return new ShellDelegateLlmClient(config.shellCommand);
    case "none":
    default:
      return new NoneLlmClient();
  }
}

class NoneLlmClient implements LLMClient {
  readonly provider = "none";
  complete(): Promise<string> {
    return Promise.resolve("");
  }
}

class LocalLlmClient implements LLMClient {
  readonly provider = "local";
  constructor(private endpoint?: string, private model?: string) {}

  async complete(prompt: string): Promise<string> {
    if (!this.endpoint) {
      return "";
    }
    try {
      const res = await fetch(this.endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          model: this.model || "local",
          messages: [{ role: "user", content: prompt }],
          stream: false,
          temperature: 0,
        }),
      });
      if (!res.ok) {
        return "";
      }
      const data = (await res.json()) as any;
      return (data?.choices?.[0]?.message?.content as string) ?? "";
    } catch {
      return "";
    }
  }
}

class CopilotLlmClient implements LLMClient {
  readonly provider = "copilot";
  constructor(private model?: string) {}

  async complete(prompt: string): Promise<string> {
    const lm = (vscode as any).lm;
    if (!lm || typeof lm.selectChatModels !== "function") {
      return ""; // VS Code too old or Copilot unavailable → deterministic fallback
    }
    try {
      const models = await lm.selectChatModels({ vendor: "copilot" });
      const model = models[0];
      if (!model) {
        return "";
      }
      const messages = [lm.ChatMessage.User(prompt)];
      const response = await model.sendRequest(messages);
      let text = "";
      for await (const fragment of response.text) {
        text += fragment;
      }
      return text;
    } catch {
      return "";
    }
  }
}

class ShellDelegateLlmClient implements LLMClient {
  readonly provider = "coding-tool-bridge";
  constructor(private command?: string) {}

  complete(prompt: string): Promise<string> {
    const cmd = this.command;
    if (!cmd) {
      return Promise.resolve("");
    }
    return new Promise((resolve) => {
      const child = cp.exec(
        cmd,
        { maxBuffer: 10 * 1024 * 1024, timeout: 60_000 },
        (err: unknown, stdout: string | Buffer) => {
          if (err) {
            resolve("");
            return;
          }
          resolve(typeof stdout === "string" ? stdout : stdout.toString());
        }
      );
      if (child.stdin) {
        child.stdin.write(prompt);
        child.stdin.end();
      }
    });
  }
}
