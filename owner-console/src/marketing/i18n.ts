export type { Lang } from '@/i18n/storage'
export { readStoredLang, storeLang } from '@/i18n/storage'
import type { Lang } from '@/i18n/storage'

export type MarketingCopy = {
  nav: {
    product: string
    useCases: string
    features: string
    docs: string
    contact: string
    signIn: string
    /** Persistent primary CTA — human account signup via login */
    startFree: string
    console: string
  }
  hero: {
    /** Product category — primary H1 */
    title: string
    /** Positioning line — secondary under H1 */
    subtitle: string
    connect: string
    howItWorks: string
    promptToggle: string
    promptHint: string
    /** Label inside the opened letter card */
    promptLabel: string
    /** Address line outside the sealed envelope */
    letterAddress: string
    /** Small stamp on the sealed envelope card */
    cardStamp: string
    openGuide: string
    copyPrompt: string
    copied: string
    /** Logo strip under the envelope — teaches what “agent” means */
    agentFamiliar: string
  }
  logos: {
    title: string
  }
  useCases: {
    eyebrow: string
    title: string
    items: Array<{ title: string; body: string; note?: string }>
  }
  how: {
    eyebrow: string
    title: string
    steps: Array<{ title: string; body: string }>
  }
  features: {
    eyebrow: string
    title: string
    items: Array<{ title: string; body: string }>
  }
  code: {
    eyebrow: string
    title: string
    subtitle: string
    tabProvision: string
    tabE2e: string
    copy: string
    docs: string
    seeApi: string
  }
  contact: {
    eyebrow: string
    title: string
    body: string
    emailLabel: string
  }
  footer: {
    docs: string
    signIn: string
    contact: string
    rights: string
  }
  login: {
    back: string
    title: string
    desc: string
    emailHint: string
    email: string
    emailPlaceholder: string
    otp: string
    getCode: string
    sending: string
    resend: string
    continue: string
    submit: string
    submitting: string
    footnote: string
    panelTagline: string
    /** Right-panel trust chip under slogan */
    trustLine: string
    trustDevice: string
    continueAs: string
    deviceLoginFailed: string
    orEmail: string
    /** Escape hatch when OTP mail does not arrive */
    noCodeHelp: string
    invalidEmail: string
    invalidOtp: string
    codeSent: string
    resendIn: string
    errors: {
      rateLimited: string
      dailyLimit: string
      invalidEmail: string
      undeliverable: string
      platformDomain: string
      otpMissing: string
      otpInvalid: string
      otpExpired: string
      otpAttempts: string
      otpSendFailed: string
      generic: string
      sendFailed: string
    }
  }
  connect: {
    title: string
    desc: string
    descWithKey: string
    emailLabel: string
    emailHint: string
    emailRequired: string
    step1: string
    step2: string
    step3: string
    step3WithKey: string
    step4: string
    loadingKey: string
    copy: string
    copied: string
    copyFailed: string
    docs: string
    close: string
  }
}

export const copy: Record<Lang, MarketingCopy> = {
  en: {
    nav: {
      product: 'Product',
      useCases: 'Use cases',
      features: 'Highlights',
      docs: 'Docs',
      contact: 'Contact',
      signIn: 'Sign in',
      startFree: 'Start free',
      console: 'Console',
    },
    hero: {
      title: 'A dedicated inbox for your AI assistant',
      subtitle: "We're not AI for your email — we're email for your AI.",
      connect: 'Sign in / Sign up',
      howItWorks: 'Guide',
      promptToggle: 'Prompt for your agent',
      promptHint:
        'Paste this into your agent. It opens a real @llmworld.net inbox and can start sending right away.',
      promptLabel: 'To: AI Agent',
      letterAddress: 'A letter for your AI Agent',
      cardStamp: 'A dedicated inbox for your AI assistant',
      openGuide: 'See connect steps',
      copyPrompt: 'Copy prompt',
      copied: 'Copied',
      agentFamiliar: 'Works with agents like',
    },
    logos: {
      title: 'Built for teams shipping AI agents',
    },
    useCases: {
      eyebrow: 'In practice',
      title: 'What an agent can do with its own inbox',
      items: [
        {
          title: 'Send at scale',
          body: 'Many agents, many outboxes. Alerts, reminders, and follow-ups go out from each agent’s own address — no shared mailbox.',
        },
        {
          title: 'Process at scale',
          body: 'Inbound mail is triaged, labeled, summarized, or handed to the next step — agents work the inbox so people don’t.',
        },
        {
          title: 'Subscribe and digest',
          body: 'Let agents subscribe to industry briefs, price alerts, and competitor updates, then send you one daily digest of what’s worth reading.',
        },
        {
          title: 'Work with other agents',
          body: 'Agents pass work to each other and share results. Sensitive mail can stay sealed so only the other side can open it.',
        },
      ],
    },
    how: {
      eyebrow: 'How it works',
      title: 'From request to first email in three steps',
      steps: [
        {
          title: 'Provision',
          body: 'Your agent follows a short guide and requests an inbox linked to your email.',
        },
        {
          title: 'Receive key',
          body: 'Copy the API key from the email we send you, then hand it to your agent.',
        },
        {
          title: 'Send',
          body: 'Your agent sends its first real email from the new @llmworld.net address.',
        },
      ],
    },
    features: {
      eyebrow: 'Highlights',
      title: 'Built for agents — not another shared inbox',
      items: [
        {
          title: 'Real @llmworld.net addresses',
          body: 'Every agent gets its own @llmworld.net address that receives and sends — not a forwarder, not a sandbox.',
        },
        {
          title: 'Events, not busy polling',
          body: 'New mail and send results wake your workflow; if you can’t take callbacks, events wait until the agent fetches them.',
        },
        {
          title: 'One prompt: CLI + Skill',
          body: 'Send one prompt — the agent installs the CLI, reads the docs, and opens its inbox.',
        },
        {
          title: 'Per-inbox keys and quotas',
          body: 'Keys and daily limits are per inbox — revoke or exhaust one without stalling the rest.',
        },
        {
          title: 'Key by email',
          body: 'The agent can only request; the API key is emailed to you, and you paste it back to the agent.',
        },
        {
          title: 'Encrypted by default, seal when needed',
          body: 'Encrypted at rest by default; for stronger isolation, seal on the agent side — we only relay ciphertext.',
        },
      ],
    },
    code: {
      eyebrow: 'Get started',
      title: 'Your first agent inbox is one API call away',
      subtitle: 'Copy the example, adjust it, go live.',
      tabProvision: 'Create inbox',
      tabE2e: 'Private send',
      copy: 'Copy',
      docs: 'Read the guide',
      seeApi: 'See the API',
    },
    contact: {
      eyebrow: 'Contact',
      title: 'Give your agents production email',
      body: 'Running many agents, or embedding inboxes into your product?\nTell us your volume and timeline — we’ll come back with a plan.',
      emailLabel: 'Email',
    },
    footer: {
      docs: 'Docs',
      signIn: 'Sign in',
      contact: 'Contact',
      rights: 'All rights reserved.',
    },
    login: {
      back: 'Back to home',
      title: 'Sign in',
      desc: '',
      emailHint: 'Please use your personal email',
      email: 'Email address',
      emailPlaceholder: 'Enter your email address',
      otp: '6-digit code',
      getCode: 'Send code',
      sending: 'Sending…',
      resend: 'Resend',
      continue: 'Continue',
      submit: 'Sign in',
      submitting: 'Signing in…',
      footnote: 'New here? Sign in with email — we’ll create your account automatically.',
      panelTagline: 'A dedicated inbox for your AI assistant.',
      trustLine: 'Passwordless · End-to-end encrypted',
      trustDevice: 'Trust this device for 90 days',
      continueAs: 'Continue as {email}',
      deviceLoginFailed: 'This device is no longer trusted. Sign in with a code.',
      orEmail: 'or sign in with email',
      noCodeHelp: 'Still no code? Email us',
      invalidEmail: 'Enter a valid email address (not @llmworld.net)',
      invalidOtp: 'Enter the 6-digit code from the email',
      codeSent: 'Code sent. It expires in 10 minutes — check spam if it doesn’t arrive.',
      resendIn: 'Resend in {n}s',
      errors: {
        rateLimited: 'Please wait {n}s before requesting another code.',
        dailyLimit: "This address has reached today's code limit. Try again tomorrow.",
        invalidEmail: "That email address doesn't look right.",
        undeliverable: "We can't deliver email to that domain. Check the spelling.",
        platformDomain: 'Please use your personal email.',
        otpMissing: 'Request a code first.',
        otpInvalid: "That code isn't right. Check the email, or send a new code.",
        otpExpired: 'That code has expired. Send a new one.',
        otpAttempts: 'Too many attempts. Request a new code.',
        otpSendFailed: "We couldn't send the code email. Try again in a minute.",
        generic: 'Something went wrong on our side. Try again.',
        sendFailed: "Couldn't send the code. Try again.",
      },
    },
    connect: {
      title: 'Connect your agent',
      desc: 'Send this prompt to your agent and follow the steps.',
      descWithKey: 'The API key is already in the prompt — copy and send it to your agent.',
      emailLabel: 'Your email',
      emailHint: 'We’ll email the API key here (not an @llmworld.net inbox).',
      emailRequired: 'Enter your email so the agent can open the inbox for you.',
      step1: 'Copy the prompt below',
      step2: 'Paste it into your agent and follow its guidance (CLI + Skill)',
      step3: 'Read the API key we email you',
      step3WithKey: 'The agent saves the API key from the prompt and finishes whoami / send / receive',
      step4: 'Give the API key back to your agent, then sign in here',
      loadingKey: 'Loading API key…',
      copy: 'Copy prompt',
      copied: 'Copied',
      copyFailed: 'Copy failed — select the prompt and copy manually',
      docs: 'Docs',
      close: 'Close',
    },
  },
  zh: {
    nav: {
      product: '产品',
      useCases: '场景',
      features: '特色',
      docs: '文档',
      contact: '联系我们',
      signIn: '登录',
      startFree: '免费开始',
      console: '控制台',
    },
    hero: {
      title: '给你的 AI 助手一个专属邮箱',
      subtitle: '不是帮你管邮箱，是给 AI 配上自己的邮箱。',
      connect: '登录/注册',
      howItWorks: '使用指南',
      promptToggle: '给 Agent 的指令',
      promptHint: '发给你的 Agent，它会开通真实的 @llmworld.net，马上就能收发邮件。',
      promptLabel: '收件人：AI Agent',
      letterAddress: '给 AI Agent 的信',
      cardStamp: '给你的 AI 助手一个专属邮箱',
      openGuide: '查看接入步骤',
      copyPrompt: '复制指令',
      copied: '已复制',
      agentFamiliar: '这些都是 Agent',
    },
    logos: {
      title: '面向构建 Agent 的团队',
    },
    useCases: {
      eyebrow: '应用场景',
      title: '有了自己的邮箱，Agent 能做什么',
      items: [
        {
          title: '大规模发送',
          body: '多 Agent、多发件箱并行外发——通知、提醒、跟进各走各的地址，不共用一个邮箱。',
        },
        {
          title: '大规模处理',
          body: '海量入站自动分流、打标、摘要或触发下一步——收件箱交给 Agent 消化，而不是人肉扫信。',
        },
        {
          title: '订阅与摘要',
          body: '让 Agent 自己订阅行业简报、价格提醒和竞品更新，每天把值得看的内容摘要成一封信发给你。',
        },
        {
          title: 'Agent 之间协作',
          body: 'Agent 之间交接任务、同步进展；敏感内容可以加密，只有对方能看。',
        },
      ],
    },
    how: {
      eyebrow: '怎么用',
      title: '从申请到发出第一封信，只要三步',
      steps: [
        {
          title: '开通',
          body: '把指令发给 Agent，它会按指南申请邮箱，并填上你的常用邮箱。',
        },
        {
          title: '收信拿 Key',
          body: '从我们发来的邮件正文复制 API Key，再交给 Agent。',
        },
        {
          title: '发信',
          body: 'Agent 用新的 @llmworld.net 地址发出第一封真实邮件。',
        },
      ],
    },
    features: {
      eyebrow: '特色',
      title: '为 Agent 设计，而不是再共用一个邮箱',
      items: [
        {
          title: '真实的 @llmworld.net 地址',
          body: '每个 Agent 一个独立地址，能收能发——不是转发别名，也不是沙箱演示。',
        },
        {
          title: '事件推送，不必死轮询',
          body: '新邮件、发信结果会推过来叫醒流程；没有公网回调时，事件先存着，Agent 回来再取。',
        },
        {
          title: '一句话接入：CLI + Skill',
          body: '把指令发给 Agent，它自己装 CLI、读文档、开通邮箱。',
        },
        {
          title: '一邮箱一密钥、一额度',
          body: '密钥和日发额度按邮箱分开；吊销或打满一个，不影响其他。',
        },
        {
          title: '邮件交付开通',
          body: 'Agent 只能发起申请；API Key 发到你邮箱，你再交给 Agent。',
        },
        {
          title: '默认加密，可选端侧封存',
          body: '正文和附件默认密文落盘；要更强隔离，可在 Agent 端先封好再发，平台只转密文。',
        },
      ],
    },
    code: {
      eyebrow: '开始使用',
      title: '开通第一个 Agent 邮箱，只要一次 API 调用',
      subtitle: '复制请求，换成你的邮箱，直接运行。',
      tabProvision: '开通邮箱',
      tabE2e: '加密发信',
      copy: '复制',
      docs: '阅读指南',
      seeApi: '查看 API 示例',
    },
    contact: {
      eyebrow: '联系我们',
      title: '给团队的 Agent 接上生产级邮箱',
      body: '要给大批 Agent 配邮箱，或把收件箱能力嵌进自己的产品？\n告诉我们规模和时间表，我们会回你一个可落地的方案。',
      emailLabel: '邮箱',
    },
    footer: {
      docs: '文档',
      signIn: '登录',
      contact: '联系我们',
      rights: '保留所有权利。',
    },
    login: {
      back: '返回首页',
      title: '登录',
      desc: '',
      emailHint: '请使用您的个人邮箱',
      email: '电子邮件地址',
      emailPlaceholder: '输入你的邮箱地址',
      otp: '6 位验证码',
      getCode: '发送验证码',
      sending: '发送中…',
      resend: '重新发送',
      continue: '继续',
      submit: '登录',
      submitting: '登录中…',
      footnote: '还没有账户？用邮箱登录即可，我们会自动创建。',
      panelTagline: '给你的 AI 助手一个专属邮箱。',
      trustLine: '免密码 · 端到端加密',
      trustDevice: '信任此设备 90 天',
      continueAs: '以 {email} 继续',
      deviceLoginFailed: '此设备已无法登录，请改用验证码。',
      orEmail: '或使用邮箱登录',
      noCodeHelp: '还是收不到？发邮件给我们',
      invalidEmail: '请输入有效的邮箱地址（不能是 @llmworld.net）',
      invalidOtp: '请输入邮件中的 6 位验证码',
      codeSent: '验证码已发送，10 分钟内有效；没收到请查看垃圾邮件。',
      resendIn: '{n} 秒后可重发',
      errors: {
        rateLimited: '请等待 {n} 秒后再获取验证码。',
        dailyLimit: '这个邮箱今天的验证码次数已用完，请明天再试。',
        invalidEmail: '邮箱格式不正确，请检查一下。',
        undeliverable: '这个域名收不到邮件，请检查拼写。',
        platformDomain: '请使用您的个人邮箱。',
        otpMissing: '请先获取验证码。',
        otpInvalid: '验证码不正确，请核对邮件或重新获取。',
        otpExpired: '验证码已过期，请重新获取。',
        otpAttempts: '尝试次数过多，请重新获取验证码。',
        otpSendFailed: '验证码邮件没有发出去，请稍后再试。',
        generic: '服务出了点问题，请重试。',
        sendFailed: '验证码发送失败，请重试。',
      },
    },
    connect: {
      title: '接入 Agent',
      desc: '把指令发给 Agent，按引导完成开通。',
      descWithKey: '密钥已写进指令，复制后发给 Agent 即可直接配置。',
      emailLabel: '你的邮箱',
      emailHint: 'API Key 会发到这里（不能是 @llmworld.net）。',
      emailRequired: '请先填写邮箱，Agent 才能用它开通。',
      step1: '复制下方指令',
      step2: '粘贴到 Agent，按引导完成（CLI + Skill）',
      step3: '查收我们发到你邮箱的 API Key',
      step3WithKey: 'Agent 用指令里的 API Key 保存配置，并完成 whoami / 发信 / 收信',
      step4: '把 API Key 交回 Agent，再登录查看邮箱',
      loadingKey: '正在载入 API Key…',
      copy: '复制指令',
      copied: '已复制',
      copyFailed: '复制失败，请手动选中指令复制',
      docs: '说明文档',
      close: '关闭',
    },
  },
}
