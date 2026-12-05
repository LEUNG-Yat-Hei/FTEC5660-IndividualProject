export type Lang = "zh-CN" | "en";

export const DEFAULT_LANG: Lang = "zh-CN";

export const LANGS: { id: Lang; label: string }[] = [
  { id: "zh-CN", label: "简体" },
  { id: "en", label: "EN" },
];

const zhCN = {
  appTitle: "AI 智能助手",
  newChat: "新对话",
  conversations: "对话记录",
  conversationsLoading: "正在加载对话…",
  conversationsEmpty: "暂无历史对话",
  conversationsLoadError: "无法加载对话记录，请稍后重试。",
  messagesLoading: "正在加载消息…",
  messagesLoadError: "无法加载此对话的消息，请稍后重试。",
  logoAlt: "FinBot",
  emptyTitle: "今天有什么可以帮您？",
  emptyIntro: "您可以咨询基金、市场策略或投资知识，也可以上传文件进行分析。",
  suggestions: [
    "如何评估一只基金的近期表现？",
    "投资中国 A 股有哪些主要风险？",
    "比较美元债券与亚太股票红利策略",
    "解释美联储降息对不同资产类别的影响",
  ],
  placeholder: "请输入您的问题，例如基金、市场或投资策略…",
  messageLabel: "输入消息",
  addFile: "添加文件",
  removeFile: (name: string) => `移除 ${name}`,
  send: "发送",
  chooseModel: "选择模型",
  compilerSwitch: "使用 LLMCompiler",
  compilerOn: "开启",
  compilerOff: "关闭",
  methodLoading: "正在加载助手设置…",
  methodLoadError: "无法加载助手设置。",
  methodUnavailable: "所选助手不可用，请检查后端配置后重试。",
  retry: "重试",
  typing: "助手正在输入",
  runningTool: (toolName: string) => `正在执行 ${toolName}…`,
  disclaimer: "AI 生成内容仅供参考，不构成任何投资建议。投资涉及风险。",
  error: "抱歉，出现错误，请稍后重试。",
  mockReply: (model: string, prompt: string, files: string[]) =>
    `这是来自 ${model} 的占位回复，后端尚未连接。\n\n您的问题：“${prompt || "（无文字）"}”` +
    (files.length ? `\n\n已收到 ${files.length} 个文件：${files.join("、")}。` : ""),
};

export type Dict = typeof zhCN;

const en: Dict = {
  appTitle: "AI Assistant",
  newChat: "New chat",
  conversations: "Conversations",
  conversationsLoading: "Loading conversations…",
  conversationsEmpty: "No conversations yet",
  conversationsLoadError: "Unable to load conversations. Please try again later.",
  messagesLoading: "Loading messages…",
  messagesLoadError: "Unable to load this conversation's messages. Please try again later.",
  logoAlt: "FinBot",
  emptyTitle: "How can I help you today?",
  emptyIntro: "Ask about funds, market strategies or investment concepts. You can also attach documents for analysis.",
  suggestions: [
    "How should I evaluate a fund's recent performance?",
    "What are the key risks of investing in China A-shares?",
    "Compare US dollar bonds with Asia Pacific equity dividend strategies",
    "Explain how a Fed rate cut affects different asset classes",
  ],
  placeholder: "Ask about funds, markets or strategies…",
  messageLabel: "Message",
  addFile: "Add file",
  removeFile: (name) => `Remove ${name}`,
  send: "Send",
  chooseModel: "Choose model",
  compilerSwitch: "Use LLMCompiler",
  compilerOn: "On",
  compilerOff: "Off",
  methodLoading: "Loading assistant settings…",
  methodLoadError: "Unable to load assistant settings.",
  methodUnavailable: "The selected assistant is unavailable. Check the backend configuration and try again.",
  retry: "Retry",
  typing: "Assistant is typing",
  runningTool: (toolName) => `Running ${toolName}…`,
  disclaimer: "AI-generated content is for reference only and does not constitute investment advice. Investment involves risks.",
  error: "Sorry, something went wrong. Please try again.",
  mockReply: (model, prompt, files) =>
    `This is a placeholder response from ${model}. The backend is not connected yet.\n\nYou asked: "${prompt || "(no text)"}"` +
    (files.length ? `\n\nReceived ${files.length} file(s): ${files.join(", ")}.` : ""),
};

export const DICT: Record<Lang, Dict> = { "zh-CN": zhCN, en };
