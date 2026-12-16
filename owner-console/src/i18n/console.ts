import { useLang } from '@/i18n/lang'
import type { Lang } from '@/i18n/storage'

export type ConsoleCopy = {
  common: {
    cancel: string
    confirm: string
    save: string
    saving: string
    create: string
    creating: string
    delete: string
    edit: string
    close: string
    done: string
    continue: string
    retry: string
    processing: string
    loadFailed: string
    saveFailed: string
    createFailed: string
    deleteFailed: string
    copy: string
    copied: string
    more: string
    none: string
    emDash: string
    unlimited: string
  }
  status: Record<string, string>
  relative: {
    justNow: string
    minutesAgo: string
    todayAt: string
    yesterdayAt: string
    daysAgo: string
  }
  shell: {
    brandTag: string
    mailboxesSection: string
    manageSection: string
    noInboxesHint: string
    mailboxesNav: string
    contactsNav: string
    webhooksNav: string
    newInboxTitle: string
    addContactTitle: string
    tabOverview: string
    tabContacts: string
    accountFallback: string
    accountSettings: string
    signOut: string
    closeMenu: string
    openMenu: string
    consoleFallback: string
    langEn: string
    langZh: string
    langAria: string
  }
  inbox: {
    usage: string
    /** Compact line: Sent today {sent}/{limit} · Storage {used} / {quota} */
    usageCompact: string
    usageTitle: string
    sentTodayRatio: string
    storageRatio: string
    remainingSend: string
    storageRemaining: string
    noSendYet: string
    sendLimitReached: string
    retentionDays: string
    planLabel: string
    quotaDay: string
    expand: string
    collapse: string
    connectTitle: string
    showConnection: string
    hideConnection: string
    reclaim: string
    copyKey: string
    keyCopied: string
    copyKeyFailed: string
    issueKey: string
    connectAgent: string
    viewConnect: string
    setupGuide: string
    apiKeyLabel: string
    baseUrl: string
    imap: string
    smtp: string
    username: string
    ports: string
    todaySend: string
    todayNewRecipients: string
    usedStorage: string
    tabInbound: string
    tabOutbound: string
    totalCount: string
    emptyInboundTitle: string
    emptyOutboundTitle: string
    emptyInboundDesc: string
    emptyOutboundDesc: string
    noSubject: string
    e2ePreview: string
    e2eBody: string
    from: string
    to: string
    cc: string
    attachments: string
    attachmentCount: string
    attachmentFallback: string
    andMorePeople: string
    prevPage: string
    nextPage: string
    reclaimTitle: string
    issueKeyTitle: string
    reclaimDesc: string
    reclaimConfirm: string
    issueConfirm: string
    reclaimNotice: string
    reclaimFailed: string
    loadMessagesFailed: string
    loadDetailFailed: string
    loadingBody: string
    noBody: string
    searchLabel: string
    searchPlaceholder: string
    searchEmptyTitle: string
    searchEmptyDesc: string
    markRead: string
    markUnread: string
    markReadFailed: string
    downloadAttachment: string
    downloadFailed: string
  }
  mailboxes: {
    title: string
    planQuotaSummary: string
    newInbox: string
    atCapTitle: string
    emptyTitle: string
    emptyDesc: string
    openInbox: string
    noNickname: string
    addBio: string
    adjustQuota: string
    retireAddress: string
    quotaChip: string
    createdAt: string
    nickUpdated: string
    bioUpdated: string
    quotaUpdated: string
    createdNotice: string
    retiredNotice: string
    nickModalTitle: string
    nickModalDesc: string
    nickLabel: string
    bioLabel: string
    bioModalTitle: string
    bioModalDesc: string
    bioPlaceholder: string
    setIdentity: string
    quotaModalTitle: string
    quotaModalDesc: string
    quotaAccountTotal: string
    quotaAllocated: string
    quotaAvailable: string
    sendAmount: string
    storageAmount: string
    dailySendLabel: string
    dailySendCapHint: string
    storageLabel: string
    sendMustBeInt: string
    sendMustBeAtLeastOne: string
    sendOverMailboxCap: string
    storageMustBeNonNeg: string
    storageMustBePositive: string
    createModalTitle: string
    createModalDesc: string
    createModalAlloc: string
    createModalAllocUnlimited: string
    createModalNoBudget: string
    createBlockedInboxCap: string
    createBlockedSend: string
    createBlockedStorage: string
    createBlockedSendAndStorage: string
    createInboxCount: string
    usernameLabel: string
    nickOptionalLabel: string
    usernameRequired: string
    usernameTooShort: string
    usernameTooLong: string
    usernameHint: string
    retireTitle: string
    retireConfirmTitle: string
    retireDesc: string
    retireConfirmDesc: string
    retireDefaultWarning: string
    retireConfirmLabel: string
    retireFailed: string
  }
  contacts: {
    title: string
    subtitle: string
    subtitleMeta: string
    contactLimitReached: string
    addContact: string
    moreActions: string
    moreGroups: string
    searchPlaceholder: string
    all: string
    ungrouped: string
    starred: string
    doNotContactFilter: string
    groups: string
    tags: string
    noCustomGroups: string
    noCustomTags: string
    newGroup: string
    newTag: string
    manageGroups: string
    manageTags: string
    emptyTitle: string
    emptyDesc: string
    sourceManual: string
    sourceAuto: string
    sourceMerged: string
    sourceImport: string
    lastSeen: string
    editContact: string
    addContactModal: string
    contactModalDesc: string
    sectionIdentity: string
    sectionEmails: string
    sectionWork: string
    sectionOrganize: string
    sectionPrefs: string
    emailLabel: string
    addEmail: string
    primaryEmail: string
    emailLabelWork: string
    emailLabelPersonal: string
    emailLabelOther: string
    nameLabel: string
    namePlaceholder: string
    givenNameLabel: string
    familyNameLabel: string
    nicknameLabel: string
    organizationLabel: string
    organizationPlaceholder: string
    departmentLabel: string
    departmentPlaceholder: string
    jobTitleLabel: string
    jobTitlePlaceholder: string
    relationLabel: string
    relationPlaceholder: string
    emailPlaceholder: string
    noteLabel: string
    notePlaceholder: string
    localeLabel: string
    timezoneLabel: string
    formalityLabel: string
    formalityAuto: string
    formalityFormal: string
    formalityCasual: string
    starredLabel: string
    doNotContactLabel: string
    groupsLabel: string
    tagsLabel: string
    noGroup: string
    groupSearchPlaceholder: string
    noMatchingGroups: string
    emailRequired: string
    emailInvalid: string
    reservedDomain: string
    undeliverable: string
    platformNotAllowed: string
    contactExists: string
    updated: string
    added: string
    deleted: string
    merged: string
    imported: string
    exported: string
    deleteContactTitle: string
    deleteContactDesc: string
    mergeContact: string
    mergeTitle: string
    mergeDesc: string
    mergeKeep: string
    mergeInto: string
    exportCsv: string
    importCsv: string
    groupNameRequired: string
    groupNameExists: string
    tagNameRequired: string
    groupCreated: string
    groupRenamed: string
    groupDeleted: string
    tagCreated: string
    tagDeleted: string
    newGroupTitle: string
    newTagTitle: string
    renameGroupTitle: string
    groupNameLabel: string
    tagNameLabel: string
    manageGroupsTitle: string
    manageGroupsDesc: string
    manageTagsTitle: string
    manageTagsDesc: string
    memberCount: string
    rename: string
    deleteGroupTitle: string
    deleteGroupDesc: string
    deleteTagTitle: string
    deleteTagDesc: string
    activityLabel: string
    messagesCount: string
    prevPage: string
    nextPage: string
    pageRange: string
  }
  webhooks: {
    title: string
    subtitle: string
    urlLabel: string
    urlPlaceholder: string
    urlRequired: string
    urlHttps: string
    eventsLabel: string
    eventsHint: string
    extraEventsLabel: string
    extraEventsPlaceholder: string
    enabledLabel: string
    create: string
    emptyTitle: string
    emptyDesc: string
    enabled: string
    disabled: string
    allEvents: string
    createdAt: string
    secretTitle: string
    secretWarning: string
    dismissSecret: string
    created: string
    deleted: string
    deleteTitle: string
    deleteDesc: string
    insecureUrl: string
    emptyEvents: string
    copyFailed: string
  }
  account: {
    title: string
    subtitle: string
    profile: string
    changeAvatar: string
    uploadAvatar: string
    remove: string
    replace: string
    nickname: string
    nicknameHint: string
    phone: string
    company: string
    address: string
    notFilled: string
    orgId: string
    showAdvanced: string
    hideAdvanced: string
    saveProfile: string
    profileSaved: string
    avatarUpdated: string
    avatarRemoved: string
    pickValidImage: string
    uploadFailed: string
    removeFailed: string
    planLimits: string
    inboxUsage: string
    inboxQuotaFull: string
    limitInboxes: string
    limitInboxesHint: string
    limitDailySend: string
    limitDailySendHint: string
    limitNewRecipients: string
    limitNewRecipientsHint: string
    limitStorage: string
    limitStorageHint: string
    limitAttachment: string
    limitAttachmentHint: string
    limitRetention: string
    limitRetentionHint: string
    days: string
    planFootnote: string
    removeAvatarTitle: string
    removeAvatarDesc: string
    avatarClickTitle: string
  }
  claim: {
    title: string
    desc: string
    claiming: string
    claimFailed: string
    errUsed: string
    errExpired: string
    errNotFound: string
    linkHint: string
    goLogin: string
    inbox: string
    baseUrl: string
    apiKey: string
    copyKey: string
    copyFailed: string
    successNote: string
    loginConsole: string
  }
  crop: {
    title: string
    hint: string
    close: string
    zoomOut: string
    zoomIn: string
    zoom: string
    rotate: string
    reset: string
    saveAvatar: string
    cropFailed: string
  }
  empty: {
    retry: string
  }
}

const en: ConsoleCopy = {
  common: {
    cancel: 'Cancel',
    confirm: 'Confirm',
    save: 'Save',
    saving: 'Saving…',
    create: 'Create',
    creating: 'Creating…',
    delete: 'Delete',
    edit: 'Edit',
    close: 'Close',
    done: 'Done',
    continue: 'Continue',
    retry: 'Retry',
    processing: 'Working…',
    loadFailed: 'Failed to load',
    saveFailed: 'Failed to save',
    createFailed: 'Failed to create',
    deleteFailed: 'Failed to delete',
    copy: 'Copy',
    copied: 'Copied to clipboard!',
    more: 'More',
    none: 'None',
    emDash: '—',
    unlimited: 'Unlimited',
  },
  status: {
    active: 'Available',
    exhausted: 'Exhausted',
    expired: 'Expired',
    revoked: 'Revoked',
    disabled: 'Disabled',
    pending: 'Pending',
    accepted: 'Accepted',
    delivered: 'Delivered',
    bounced: 'Bounced',
    deferred: 'Deferred',
    failed: 'Failed',
    queued: 'Queued',
    sent: 'Sent',
    rejected: 'Rejected',
  },
  relative: {
    justNow: 'Just now',
    minutesAgo: '{n} min ago',
    todayAt: 'Today {t}',
    yesterdayAt: 'Yesterday {t}',
    daysAgo: '{n} days ago',
  },
  shell: {
    brandTag: 'Console',
    mailboxesSection: 'Inboxes',
    manageSection: 'Manage',
    noInboxesHint: 'No inboxes yet — create one with +',
    mailboxesNav: 'Mailboxes',
    contactsNav: 'Contacts',
    webhooksNav: 'Webhooks',
    newInboxTitle: 'New inbox',
    addContactTitle: 'Add contact',
    tabOverview: 'Overview',
    tabContacts: 'Contacts',
    accountFallback: 'Account',
    accountSettings: 'Account settings',
    signOut: 'Sign out',
    closeMenu: 'Close menu',
    openMenu: 'Open menu',
    consoleFallback: 'Console',
    langEn: 'EN',
    langZh: '中文',
    langAria: 'Language',
  },
  inbox: {
    usage: 'Usage',
    usageCompact: 'Sent today {sent}/{limit} · Storage {used} / {quota}',
    usageTitle: 'Today’s quota',
    sentTodayRatio: '{sent} / {limit}',
    storageRatio: '{used} / {quota}',
    remainingSend: '{n} left today',
    storageRemaining: '{remaining} free',
    noSendYet: 'No mail sent from this inbox today.',
    sendLimitReached: 'Daily send limit reached for this inbox.',
    retentionDays: 'Retention {n} days',
    planLabel: 'Plan {plan}',
    quotaDay: 'Day {day}',
    expand: 'Expand',
    collapse: 'Collapse',
    connectTitle: 'API Key',
    showConnection: 'Connection details',
    hideConnection: 'Hide details',
    reclaim: 'Rotate key',
    copyKey: 'Copy',
    keyCopied: 'Copied to clipboard!',
    copyKeyFailed: 'Couldn’t copy the API key',
    issueKey: 'Issue API key',
    connectAgent: 'Connect agent',
    viewConnect: 'View setup',
    setupGuide: 'Setup guide',
    apiKeyLabel: 'API Key',
    baseUrl: 'Base URL',
    imap: 'IMAP',
    smtp: 'SMTP',
    username: 'Username',
    ports: 'Ports',
    todaySend: 'Sent today',
    todayNewRecipients: 'New recipients today (account)',
    usedStorage: 'Storage used',
    tabInbound: 'Inbox',
    tabOutbound: 'Sent',
    totalCount: '{n} total',
    emptyInboundTitle: 'No incoming mail',
    emptyOutboundTitle: 'No sent mail',
    emptyInboundDesc: 'This address is ready. Mail sent to it will show up here.',
    emptyOutboundDesc: 'Messages sent from this address will show up here.',
    noSubject: '(No subject)',
    e2ePreview: 'End-to-end ciphertext — view in the agent',
    e2eBody: 'End-to-end ciphertext — decrypt in the agent.',
    from: 'From',
    to: 'To',
    cc: 'Cc',
    attachments: 'Attachments',
    attachmentCount: '{n}',
    attachmentFallback: 'Attachment',
    andMorePeople: '{shown} +{n} more',
    prevPage: 'Previous',
    nextPage: 'Next',
    reclaimTitle: 'Rotate API key',
    issueKeyTitle: 'Issue API key',
    reclaimDesc:
      'A new API key will be shown here for copying, and emailed to your owner address. The current inbox key stops working right away.',
    reclaimConfirm: 'Rotate key',
    issueConfirm: 'Issue',
    reclaimNotice:
      'New API key ready — copy it below. The same key was emailed to you; the previous key no longer works.',
    reclaimFailed: 'Couldn’t rotate the key',
    loadMessagesFailed: 'Failed to load messages',
    loadDetailFailed: 'Failed to load message',
    loadingBody: 'Loading body…',
    noBody: '(No body)',
    searchLabel: 'Search messages',
    searchPlaceholder: 'Subject, from, to, or preview',
    searchEmptyTitle: 'No matching messages',
    searchEmptyDesc: 'Try another word. Search covers recent mail in this folder.',
    markRead: 'Mark read',
    markUnread: 'Mark unread',
    markReadFailed: 'Couldn’t update read state',
    downloadAttachment: 'Download',
    downloadFailed: 'Download failed',
  },
  mailboxes: {
    title: 'Mailboxes',
    planQuotaSummary: 'Account quota ({plan}): {send} · {storage}',
    newInbox: 'New inbox',
    atCapTitle: 'Inbox limit reached. Retire an existing inbox first.',
    emptyTitle: 'No inboxes yet',
    emptyDesc: 'Create an *@llmworld.net address, or connect an agent to provision one.',
    openInbox: 'Open inbox',
    noNickname: 'No display name',
    addBio: 'Add a short bio',
    adjustQuota: 'Adjust quota',
    retireAddress: 'Retire address',
    quotaChip: '{send} · {storage} · Adjust',
    createdAt: 'Created {date}',
    nickUpdated: 'Display name updated',
    bioUpdated: 'Bio updated',
    quotaUpdated: 'Inbox quota updated',
    createdNotice: 'Inbox created — check your owner email for the API key',
    retiredNotice: 'Retired {email}',
    nickModalTitle: 'Edit display name',
    nickModalDesc: 'Shown as the sender name on outbound mail',
    nickLabel: 'Display name',
    bioLabel: 'Bio',
    bioModalTitle: 'Agent bio',
    bioModalDesc: 'One line describing this agent’s role',
    bioPlaceholder: 'e.g. I’m an always-on support agent — ask me anything.',
    setIdentity: 'Set display name',
    quotaModalTitle: 'Adjust inbox quota',
    quotaModalDesc: 'Send and storage are carved from the account pool; inbox totals cannot exceed it.',
    quotaAccountTotal: 'Account quota: {send} · {storage}',
    quotaAllocated: 'Allocated: {send} · {storage}',
    quotaAvailable: 'Available: {send} · {storage}',
    sendAmount: '{n}/day',
    storageAmount: '{n} GiB',
    dailySendLabel: 'Daily send limit',
    dailySendCapHint: 'Each inbox can send at most {n} emails per day',
    storageLabel: 'Storage (GiB)',
    sendMustBeInt: 'Daily send must be a non-negative integer',
    sendMustBeAtLeastOne: 'Daily send must be at least 1 (0 is not allowed)',
    sendOverMailboxCap: 'Each inbox can send at most {n} emails per day',
    storageMustBeNonNeg: 'Storage must be a non-negative number (GiB)',
    storageMustBePositive: 'Storage must be greater than 0 GiB (0 is not allowed)',
    createModalTitle: 'New inbox',
    createModalDesc:
      'Creates an *@{domain} address; the API key is emailed to your owner address.',
    createModalAlloc:
      'This inbox will get: {send} · {storage} (default up to 50/day and 1 GiB).',
    createModalAllocUnlimited: 'This inbox will get unlimited send and storage.',
    createModalNoBudget:
      'No send or storage left to allocate. Lower another inbox’s limits first.',
    createBlockedInboxCap:
      'Cannot create: inbox count is full. Retire one inbox first — its send and storage return to the account.',
    createBlockedSend:
      'Cannot create: no daily send left. Open an inbox → Adjust quota and free some daily send.',
    createBlockedStorage:
      'Cannot create: no storage left. Open an inbox → Adjust quota and free some storage.',
    createBlockedSendAndStorage:
      'Cannot create: send and storage are both fully allocated. Open an inbox → Adjust quota and free some quota.',
    createInboxCount: 'Inboxes: {used} / {max}',
    usernameLabel: 'Username',
    nickOptionalLabel: 'Display name (optional)',
    usernameRequired: 'Enter a username',
    usernameTooShort: 'Username must be more than 6 characters (at least 7)',
    usernameTooLong: 'Username must be at most 64 characters (RFC 5321 local-part limit)',
    usernameHint: '7–64 characters; letters, digits, . _ -',
    retireTitle: 'Retire inbox',
    retireConfirmTitle: 'Confirm retirement',
    retireDesc:
      'Retire {email}? Messages, threads, drafts, attachments, and API keys are deleted. The address cannot be recreated.',
    retireConfirmDesc: '{warning}\n\nAbout to retire {email}',
    retireDefaultWarning:
      'This permanently deletes mailbox data (mail, keys, attachments) and retires the address; the same name cannot be created again.',
    retireConfirmLabel: 'Retire',
    retireFailed: 'Failed to retire',
  },
  contacts: {
    title: 'Contacts',
    subtitle: 'This inbox only',
    subtitleMeta: '{n} / {max} contacts',
    contactLimitReached: 'Contact limit reached ({max})',
    addContact: 'Add contact',
    moreActions: 'More',
    moreGroups: 'More groups',
    searchPlaceholder: 'Search name, email, company, note…',
    all: 'All',
    ungrouped: 'Ungrouped',
    starred: 'Starred',
    doNotContactFilter: 'Do not contact',
    groups: 'Groups',
    tags: 'Tags',
    noCustomGroups: 'No custom groups',
    noCustomTags: 'No tags yet',
    newGroup: 'New group',
    newTag: 'New tag',
    manageGroups: 'Manage groups',
    manageTags: 'Manage tags',
    emptyTitle: 'No contacts yet',
    emptyDesc:
      'Addresses seen by this inbox are collected after send/receive. You can also add, import, or merge.',
    sourceManual: 'Added',
    sourceAuto: 'From mail',
    sourceMerged: 'Merged',
    sourceImport: 'Imported',
    lastSeen: 'Seen {t}',
    editContact: 'Edit contact',
    addContactModal: 'Add contact',
    contactModalDesc: 'Belongs to this inbox / agent only — not shared with other inboxes',
    sectionIdentity: 'Identity',
    sectionEmails: 'Email addresses',
    sectionWork: 'Work',
    sectionOrganize: 'Groups & tags',
    sectionPrefs: 'Preferences',
    emailLabel: 'Email',
    addEmail: 'Add email',
    primaryEmail: 'Primary',
    emailLabelWork: 'Work',
    emailLabelPersonal: 'Personal',
    emailLabelOther: 'Other',
    nameLabel: 'Display name',
    namePlaceholder: 'e.g. Alex Chen',
    givenNameLabel: 'Given name',
    familyNameLabel: 'Family name',
    nicknameLabel: 'Nickname',
    organizationLabel: 'Organization',
    organizationPlaceholder: 'e.g. Acme Inc.',
    departmentLabel: 'Department',
    departmentPlaceholder: 'e.g. Product',
    jobTitleLabel: 'Job title',
    jobTitlePlaceholder: 'e.g. Product Manager',
    relationLabel: 'Relation',
    relationPlaceholder: 'e.g. customer, colleague, vendor',
    emailPlaceholder: 'name@company.com',
    noteLabel: 'Note',
    notePlaceholder: 'e.g. met at a conference; handles purchasing',
    localeLabel: 'Locale',
    timezoneLabel: 'Timezone',
    formalityLabel: 'Tone',
    formalityAuto: 'Auto',
    formalityFormal: 'Formal',
    formalityCasual: 'Casual',
    starredLabel: 'Starred',
    doNotContactLabel: 'Do not contact',
    groupsLabel: 'Group',
    tagsLabel: 'Tags',
    noGroup: 'No group',
    groupSearchPlaceholder: 'Search groups',
    noMatchingGroups: 'No matching groups',
    emailRequired: 'Enter an email',
    emailInvalid: 'Invalid email format',
    reservedDomain: 'That domain is reserved/test and cannot be a contact',
    undeliverable: 'That domain cannot receive mail — check the spelling',
    platformNotAllowed: 'That address type cannot be added as a contact',
    contactExists: 'Contact already exists',
    updated: 'Contact updated',
    added: 'Contact added',
    deleted: 'Deleted',
    merged: 'Contacts merged',
    imported: 'Import finished: +{created} · updated {updated} · skipped {skipped}',
    exported: 'CSV downloaded',
    deleteContactTitle: 'Delete contact',
    deleteContactDesc: 'Delete {email}?',
    mergeContact: 'Merge',
    mergeTitle: 'Merge contacts',
    mergeDesc: 'Keep one contact and fold the other into it (emails, group, notes).',
    mergeKeep: 'Keep',
    mergeInto: 'Merge into kept contact',
    exportCsv: 'Export CSV',
    importCsv: 'Import CSV',
    groupNameRequired: 'Enter a group name',
    groupNameExists: 'A group with this name already exists',
    tagNameRequired: 'Enter a tag name',
    groupCreated: 'Group created',
    groupRenamed: 'Group renamed',
    groupDeleted: 'Group deleted',
    tagCreated: 'Tag created',
    tagDeleted: 'Tag deleted',
    newGroupTitle: 'New group',
    newTagTitle: 'New tag',
    renameGroupTitle: 'Rename group',
    groupNameLabel: 'Group name',
    tagNameLabel: 'Tag name',
    manageGroupsTitle: 'Manage groups',
    manageGroupsDesc: 'Rename or delete groups; contacts return to Ungrouped when a group is deleted',
    manageTagsTitle: 'Manage tags',
    manageTagsDesc: 'Delete a tag to remove it from all contacts',
    memberCount: '{n} people',
    rename: 'Rename',
    deleteGroupTitle: 'Delete group',
    deleteGroupDesc: 'Delete group “{name}”? Contacts will become ungrouped.',
    deleteTagTitle: 'Delete tag',
    deleteTagDesc: 'Delete tag “{name}”?',
    activityLabel: 'Activity',
    messagesCount: '{n} messages',
    prevPage: 'Previous',
    nextPage: 'Next',
    pageRange: '{from}–{to} of {total}',
  },
  webhooks: {
    title: 'Webhooks',
    subtitle: 'HTTPS endpoints notified when mail events happen.',
    urlLabel: 'Endpoint URL',
    urlPlaceholder: 'https://example.com/hooks/agentpost',
    urlRequired: 'Enter a webhook URL',
    urlHttps: 'Webhook URL must start with https://',
    eventsLabel: 'Event types',
    eventsHint: 'Leave empty to receive every event.',
    extraEventsLabel: 'Other event types',
    extraEventsPlaceholder: 'message.delivered, message.bounced',
    enabledLabel: 'Enabled',
    create: 'Create webhook',
    emptyTitle: 'No webhooks yet',
    emptyDesc: 'Add an HTTPS URL to receive mail events.',
    enabled: 'Enabled',
    disabled: 'Disabled',
    allEvents: 'All events',
    createdAt: 'Created {time}',
    secretTitle: 'Signing secret',
    secretWarning:
      'Copy this secret now. It is shown only once and cannot be retrieved later.',
    dismissSecret: 'I’ve saved it',
    created: 'Webhook created',
    deleted: 'Webhook deleted',
    deleteTitle: 'Delete webhook',
    deleteDesc: 'Stop delivering events to {url}?',
    insecureUrl: 'Webhook URL must use https://',
    emptyEvents: 'Choose at least one event type, or leave the list empty for all events.',
    copyFailed: 'Couldn’t copy the secret — select it and copy manually',
  },
  account: {
    title: 'Account',
    subtitle: 'Profile and plan usage',
    profile: 'Profile',
    changeAvatar: 'Change avatar',
    uploadAvatar: 'Upload avatar',
    remove: 'Remove',
    replace: 'Change',
    nickname: 'Display name',
    nicknameHint: 'Defaults to your bound email',
    phone: 'Phone',
    company: 'Company',
    address: 'Address',
    notFilled: 'Not set',
    orgId: 'Org ID: {id}',
    showAdvanced: 'Advanced',
    hideAdvanced: 'Hide advanced',
    saveProfile: 'Save profile',
    profileSaved: 'Profile saved',
    avatarUpdated: 'Avatar updated',
    avatarRemoved: 'Avatar removed',
    pickValidImage: 'Choose a valid image',
    uploadFailed: 'Upload failed',
    removeFailed: 'Failed to remove',
    planLimits: 'Plan & limits',
    inboxUsage: 'Inbox usage',
    inboxQuotaFull: 'Quota full. Retire an inbox you no longer use to free a slot.',
    limitInboxes: 'Inboxes',
    limitInboxesHint: 'Account total',
    limitDailySend: 'Daily send',
    limitDailySendHint: 'Account pool, allocatable',
    limitNewRecipients: 'New recipients/day',
    limitNewRecipientsHint: 'Account-wide',
    limitStorage: 'Storage',
    limitStorageHint: 'Account pool, allocatable',
    limitAttachment: 'Per attachment',
    limitAttachmentHint: 'Max size',
    limitRetention: 'Retention',
    limitRetentionHint: 'Auto-delete after',
    days: '{n} days',
    planFootnote:
      'Daily send and storage are account pools — split them across inboxes under Mailboxes. Attachment size and retention apply account-wide.',
    removeAvatarTitle: 'Remove avatar',
    removeAvatarDesc: 'Remove the current avatar? The sidebar will fall back to initials.',
    avatarClickTitle: 'Click to change avatar (center-cropped square, matches sidebar)',
  },
  claim: {
    title: 'Claim API key',
    desc: 'This claim link works once. Copy the key for your agent and store it safely. Refreshing this tab may still show the key until you close it.',
    claiming: 'Claiming…',
    claimFailed: 'Claim failed',
    errUsed: 'This claim link was already used.',
    errExpired: 'This claim link has expired.',
    errNotFound: 'Claim link not found.',
    linkHint:
      'This link may have been used or expired. Sign in to the console and rotate the key from Mailboxes.',
    goLogin: 'Sign in',
    inbox: 'Inbox',
    baseUrl: 'Base URL',
    apiKey: 'API Key',
    copyKey: 'Copy API key',
    copyFailed: 'Couldn’t copy automatically — the key is selected above; copy it manually.',
    successNote: 'Copy this API key now and give it to your agent. Store it safely.',
    loginConsole: 'Open console',
  },
  crop: {
    title: 'Crop avatar',
    hint: 'Drag to reposition; scroll or use the slider to zoom',
    close: 'Close',
    zoomOut: 'Zoom out',
    zoomIn: 'Zoom in',
    zoom: 'Zoom',
    rotate: 'Rotate',
    reset: 'Reset',
    saveAvatar: 'Save avatar',
    cropFailed: 'Crop failed',
  },
  empty: {
    retry: 'Retry',
  },
}

const zh: ConsoleCopy = {
  common: {
    cancel: '取消',
    confirm: '确认',
    save: '保存',
    saving: '保存中…',
    create: '创建',
    creating: '创建中…',
    delete: '删除',
    edit: '编辑',
    close: '关闭',
    done: '完成',
    continue: '继续',
    retry: '重试',
    processing: '处理中…',
    loadFailed: '加载失败',
    saveFailed: '保存失败',
    createFailed: '创建失败',
    deleteFailed: '删除失败',
    copy: '复制',
    copied: '已复制到剪贴板！',
    more: '更多',
    none: '无',
    emDash: '—',
    unlimited: '无限',
  },
  status: {
    active: '可用',
    exhausted: '已用尽',
    expired: '已过期',
    revoked: '已作废',
    disabled: '已禁用',
    pending: '待确认',
    accepted: '已接受',
    delivered: '已送达',
    bounced: '退信',
    deferred: '延迟',
    failed: '失败',
    queued: '排队中',
    sent: '已发送',
    rejected: '已拒绝',
  },
  relative: {
    justNow: '刚刚',
    minutesAgo: '{n} 分钟前',
    todayAt: '今天 {t}',
    yesterdayAt: '昨天 {t}',
    daysAgo: '{n} 天前',
  },
  shell: {
    brandTag: '控制台',
    mailboxesSection: '邮箱',
    manageSection: '管理',
    noInboxesHint: '暂无邮箱，点 + 新建',
    mailboxesNav: '邮箱管理',
    contactsNav: '联系人',
    webhooksNav: 'Webhook',
    newInboxTitle: '新建邮箱地址',
    addContactTitle: '添加联系人',
    tabOverview: '概览',
    tabContacts: '联系人',
    accountFallback: '账号',
    accountSettings: '账号设置',
    signOut: '退出登录',
    closeMenu: '关闭菜单',
    openMenu: '打开菜单',
    consoleFallback: '控制台',
    langEn: 'EN',
    langZh: '中文',
    langAria: '语言',
  },
  inbox: {
    usage: '用量',
    usageCompact: '今日发信 {sent}/{limit} · 容量 {used} / {quota}',
    usageTitle: '今日额度',
    sentTodayRatio: '{sent} / {limit}',
    storageRatio: '{used} / {quota}',
    remainingSend: '今日还可发 {n} 封',
    storageRemaining: '剩余 {remaining}',
    noSendYet: '今天还没有从本邮箱发信。',
    sendLimitReached: '本邮箱已达今日发信上限。',
    retentionDays: '保留 {n} 天',
    planLabel: '计划 {plan}',
    quotaDay: '日期 {day}',
    expand: '展开',
    collapse: '收起',
    connectTitle: 'API Key',
    showConnection: '连接信息',
    hideConnection: '收起连接信息',
    reclaim: '更换密钥',
    copyKey: '复制',
    keyCopied: '已复制到剪贴板！',
    copyKeyFailed: '复制 API Key 失败',
    issueKey: '签发 API Key',
    connectAgent: '接入 Agent',
    viewConnect: '查看接入',
    setupGuide: '接入说明',
    apiKeyLabel: 'API Key',
    baseUrl: 'Base URL',
    imap: 'IMAP',
    smtp: 'SMTP',
    username: '用户名',
    ports: '端口',
    todaySend: '今日已发送',
    todayNewRecipients: '今日新收件人（账号）',
    usedStorage: '已用容量',
    tabInbound: '收信',
    tabOutbound: '发信',
    totalCount: '共 {n} 条',
    emptyInboundTitle: '暂无收信',
    emptyOutboundTitle: '暂无发信',
    emptyInboundDesc: '这个地址已可用。有人写信过来，就会出现在这里。',
    emptyOutboundDesc: '从这个地址发出的邮件会出现在这里。',
    noSubject: '(无主题)',
    e2ePreview: '端到端密文，请在 Agent 侧查看',
    e2eBody: '端到端密文，请在 Agent 侧解密查看。',
    from: '发件人',
    to: '收件人',
    cc: '抄送',
    attachments: '附件',
    attachmentCount: '{n} 个',
    attachmentFallback: '附件',
    andMorePeople: '{shown} 等 {n} 人',
    prevPage: '上一页',
    nextPage: '下一页',
    reclaimTitle: '更换 API Key',
    issueKeyTitle: '签发 API Key',
    reclaimDesc: '新密钥会在此展示供复制，并同步发到主人邮箱；当前邮箱密钥会立刻失效。',
    reclaimConfirm: '更换密钥',
    issueConfirm: '签发',
    reclaimNotice: '新的 API Key 已就绪，请在下方复制；同一密钥也已发到主人邮箱，旧密钥已失效。',
    reclaimFailed: '更换密钥失败',
    loadMessagesFailed: '加载消息失败',
    loadDetailFailed: '加载邮件详情失败',
    loadingBody: '加载正文…',
    noBody: '（无正文）',
    searchLabel: '搜索邮件',
    searchPlaceholder: '主题、发件人、收件人或摘要',
    searchEmptyTitle: '没有匹配的邮件',
    searchEmptyDesc: '换个关键词。搜索覆盖此文件夹最近的邮件。',
    markRead: '标为已读',
    markUnread: '标为未读',
    markReadFailed: '更新已读状态失败',
    downloadAttachment: '下载',
    downloadFailed: '下载失败',
  },
  mailboxes: {
    title: '邮箱管理',
    planQuotaSummary: '主账号额度（{plan}）：{send} · {storage}',
    newInbox: '新建邮箱',
    atCapTitle: '已达邮箱上限，请先注销一个现有邮箱',
    emptyTitle: '还没有邮箱',
    emptyDesc: '新建一个 *@llmworld.net 地址，或通过 Agent 一键接入开通。',
    openInbox: '打开收件箱',
    noNickname: '未设置昵称',
    addBio: '添加简介',
    adjustQuota: '调整配额',
    retireAddress: '注销地址',
    quotaChip: '{send} · {storage} · 调整',
    createdAt: '创建于 {date}',
    nickUpdated: '发信昵称已更新',
    bioUpdated: '身份简介已更新',
    quotaUpdated: '邮箱配额已更新',
    createdNotice: '邮箱已创建，请查收主人邮箱中的 API Key',
    retiredNotice: '已注销 {email}',
    nickModalTitle: '修改发信昵称',
    nickModalDesc: '该昵称将作为发件人名称展示',
    nickLabel: '发信昵称',
    bioLabel: '简介',
    bioModalTitle: '填写身份简介',
    bioModalDesc: '一句话介绍该 Agent 的身份与用途',
    bioPlaceholder: '例如，我是全天候在线客服，你有任何问题都可以向我反馈。',
    setIdentity: '设置发信昵称',
    quotaModalTitle: '调整邮箱配额',
    quotaModalDesc: '发送与存储从主账号额度中分配，各邮箱总和不可超过主账号上限。',
    quotaAccountTotal: '主账号额度：{send} · {storage}',
    quotaAllocated: '已分配额度：{send} · {storage}',
    quotaAvailable: '可分配额度：{send} · {storage}',
    sendAmount: '每日 {n} 封',
    storageAmount: '{n} GiB',
    dailySendLabel: '每日发送（封）',
    dailySendCapHint: '单个邮箱每天最多 {n} 封',
    storageLabel: '存储（GiB）',
    sendMustBeInt: '每日发送须为非负整数',
    sendMustBeAtLeastOne: '每日发送须 ≥ 1（不能设为 0）',
    sendOverMailboxCap: '单个邮箱每天最多 {n} 封',
    storageMustBeNonNeg: '存储须为非负数（GiB）',
    storageMustBePositive: '存储须大于 0 GiB（不能设为 0）',
    createModalTitle: '新建邮箱',
    createModalDesc:
      '将创建 *@{domain} 地址，API Key 发到主人邮箱。',
    createModalAlloc:
      '本次将分配：{send} · {storage}（默认可到 50 封 / 1 GiB）。',
    createModalAllocUnlimited: '本次将分配无限发送与存储。',
    createModalNoBudget:
      '发送或存储可分配额度为 0，请先降低其他邮箱配额后再创建。',
    createBlockedInboxCap:
      '无法新建：邮箱数量已满。请先注销一个邮箱——其发送与存储会退回主账号。',
    createBlockedSend:
      '无法新建：发送额度已分完。请到某个邮箱「调整配额」，腾出每日发送。',
    createBlockedStorage:
      '无法新建：存储额度已分完。请到某个邮箱「调整配额」，腾出存储。',
    createBlockedSendAndStorage:
      '无法新建：发送与存储都已分完。请到某个邮箱「调整配额」，腾出额度。',
    createInboxCount: '邮箱数量：{used} / {max}',
    usernameLabel: '用户名',
    nickOptionalLabel: '发信昵称（可选）',
    usernameRequired: '请填写邮箱用户名',
    usernameTooShort: '用户名须大于 6 位（至少 7 个字符）',
    usernameTooLong: '用户名最长 64 个字符（RFC 5321 本地部分上限）',
    usernameHint: '7–64 位；字母、数字、. _ -',
    retireTitle: '注销邮箱地址',
    retireConfirmTitle: '再次确认注销',
    retireDesc:
      '确定注销 {email}？邮件、会话、草稿、附件与 API Key 将一并删除，且无法再次创建同名邮箱。',
    retireConfirmDesc: '{warning}\n\n即将注销 {email}',
    retireDefaultWarning:
      '确认后将永久删除该邮箱数据（邮件、密钥、附件）并注销地址，无法再次创建同名邮箱。',
    retireConfirmLabel: '确认注销',
    retireFailed: '注销失败',
  },
  contacts: {
    title: '联系人',
    subtitle: '仅此邮箱',
    subtitleMeta: '共 {n} 人 · 上限 {max}',
    contactLimitReached: '联系人已达上限（{max}）',
    addContact: '添加联系人',
    moreActions: '更多',
    moreGroups: '更多分组',
    searchPlaceholder: '搜索姓名、邮箱、公司、备注…',
    all: '全部',
    ungrouped: '未分组',
    starred: '星标',
    doNotContactFilter: '勿联络',
    groups: '分组',
    tags: '标签',
    noCustomGroups: '暂无自定义分组',
    noCustomTags: '暂无标签',
    newGroup: '新建分组',
    newTag: '新建标签',
    manageGroups: '管理分组',
    manageTags: '管理标签',
    emptyTitle: '暂无联系人',
    emptyDesc: '本邮箱与外域收发后会自动收录；也可手动添加、导入或合并。',
    sourceManual: '已添加',
    sourceAuto: '来自邮件',
    sourceMerged: '已合并',
    sourceImport: '已导入',
    lastSeen: '最近 {t}',
    editContact: '编辑联系人',
    addContactModal: '添加联系人',
    contactModalDesc: '仅属于当前邮箱 / Agent，不会与其它邮箱混用',
    sectionIdentity: '身份',
    sectionEmails: '邮箱地址',
    sectionWork: '工作',
    sectionOrganize: '分组与标签',
    sectionPrefs: '偏好',
    emailLabel: '邮箱',
    addEmail: '添加邮箱',
    primaryEmail: '主邮箱',
    emailLabelWork: '工作',
    emailLabelPersonal: '个人',
    emailLabelOther: '其他',
    nameLabel: '显示名',
    namePlaceholder: '例如：张三',
    givenNameLabel: '名',
    familyNameLabel: '姓',
    nicknameLabel: '昵称',
    organizationLabel: '公司 / 组织',
    organizationPlaceholder: '例如：某某科技',
    departmentLabel: '部门',
    departmentPlaceholder: '例如：产品部',
    jobTitleLabel: '职位',
    jobTitlePlaceholder: '例如：产品经理',
    relationLabel: '关系',
    relationPlaceholder: '例如：客户、同事、供应商',
    emailPlaceholder: 'name@company.com',
    noteLabel: '备注',
    notePlaceholder: '例如：展会认识，负责采购',
    localeLabel: '语言',
    timezoneLabel: '时区',
    formalityLabel: '语气',
    formalityAuto: '自动',
    formalityFormal: '正式',
    formalityCasual: '随意',
    starredLabel: '星标',
    doNotContactLabel: '勿联络',
    groupsLabel: '分组',
    tagsLabel: '标签',
    noGroup: '未分组',
    groupSearchPlaceholder: '搜索分组',
    noMatchingGroups: '没有匹配的分组',
    emailRequired: '请填写邮箱',
    emailInvalid: '邮箱格式不正确',
    reservedDomain: '该域名是保留/测试域名，不能作为联系人',
    undeliverable: '该邮箱域名无法接收邮件，请检查是否拼写错误',
    platformNotAllowed: '不能添加该类型地址为联系人',
    contactExists: '该联系人已存在',
    updated: '联系人已更新',
    added: '联系人已添加',
    deleted: '已删除',
    merged: '联系人已合并',
    imported: '导入完成：新增 {created} · 更新 {updated} · 跳过 {skipped}',
    exported: '已下载 CSV',
    deleteContactTitle: '删除联系人',
    deleteContactDesc: '确定删除 {email}？',
    mergeContact: '合并',
    mergeTitle: '合并联系人',
    mergeDesc: '保留一人，将另一人的邮箱、分组与备注并入。',
    mergeKeep: '保留',
    mergeInto: '并入保留的联系人',
    exportCsv: '导出 CSV',
    importCsv: '导入 CSV',
    groupNameRequired: '请填写分组名称',
    groupNameExists: '已有同名分组',
    tagNameRequired: '请填写标签名称',
    groupCreated: '分组已创建',
    groupRenamed: '分组已重命名',
    groupDeleted: '分组已删除',
    tagCreated: '标签已创建',
    tagDeleted: '标签已删除',
    newGroupTitle: '新建分组',
    newTagTitle: '新建标签',
    renameGroupTitle: '重命名分组',
    groupNameLabel: '分组名称',
    tagNameLabel: '标签名称',
    manageGroupsTitle: '管理分组',
    manageGroupsDesc: '重命名或删除分组；删除后联系人回到未分组',
    manageTagsTitle: '管理标签',
    manageTagsDesc: '删除标签会从所有联系人上移除',
    memberCount: '{n} 人',
    rename: '重命名',
    deleteGroupTitle: '删除分组',
    deleteGroupDesc: '删除分组「{name}」？联系人会回到未分组。',
    deleteTagTitle: '删除标签',
    deleteTagDesc: '删除标签「{name}」？',
    activityLabel: '往来',
    messagesCount: '{n} 封',
    prevPage: '上一页',
    nextPage: '下一页',
    pageRange: '{from}–{to} / {total}',
  },
  webhooks: {
    title: 'Webhook',
    subtitle: '邮件事件发生时，向 HTTPS 地址推送通知。',
    urlLabel: '回调地址',
    urlPlaceholder: 'https://example.com/hooks/agentpost',
    urlRequired: '请填写 Webhook 地址',
    urlHttps: 'Webhook 地址必须以 https:// 开头',
    eventsLabel: '事件类型',
    eventsHint: '留空则接收全部事件。',
    extraEventsLabel: '其他事件类型',
    extraEventsPlaceholder: 'message.delivered, message.bounced',
    enabledLabel: '启用',
    create: '创建 Webhook',
    emptyTitle: '还没有 Webhook',
    emptyDesc: '添加一个 HTTPS 地址以接收邮件事件。',
    enabled: '已启用',
    disabled: '已停用',
    allEvents: '全部事件',
    createdAt: '创建于 {time}',
    secretTitle: '签名密钥',
    secretWarning: '请立即复制。密钥只显示这一次，之后无法再查看。',
    dismissSecret: '我已保存',
    created: 'Webhook 已创建',
    deleted: 'Webhook 已删除',
    deleteTitle: '删除 Webhook',
    deleteDesc: '停止向 {url} 推送事件？',
    insecureUrl: 'Webhook 地址必须使用 https://',
    emptyEvents: '请至少选择一种事件，或留空以接收全部事件。',
    copyFailed: '复制失败，请手动选中密钥复制',
  },
  account: {
    title: '账号',
    subtitle: '管理个人资料与套餐用量',
    profile: '个人资料',
    changeAvatar: '更换头像',
    uploadAvatar: '上传头像',
    remove: '移除',
    replace: '更换',
    nickname: '昵称',
    nicknameHint: '默认等于绑定邮箱',
    phone: '手机号',
    company: '公司',
    address: '地址',
    notFilled: '未填写',
    orgId: '组织 ID：{id}',
    showAdvanced: '高级信息',
    hideAdvanced: '收起高级信息',
    saveProfile: '保存资料',
    profileSaved: '资料已保存',
    avatarUpdated: '头像已更新',
    avatarRemoved: '头像已移除',
    pickValidImage: '请选择有效图片',
    uploadFailed: '上传失败',
    removeFailed: '移除失败',
    planLimits: '套餐与额度',
    inboxUsage: '邮箱占用',
    inboxQuotaFull: '额度已满。注销不再使用的邮箱即可腾出名额。',
    limitInboxes: '邮箱数',
    limitInboxesHint: '账号合计',
    limitDailySend: '日发送',
    limitDailySendHint: '主账号总额，可分配到各邮箱',
    limitNewRecipients: '日新收件人',
    limitNewRecipientsHint: '主账号统一计数',
    limitStorage: '存储',
    limitStorageHint: '主账号总额，可分配到各邮箱',
    limitAttachment: '单附件',
    limitAttachmentHint: '上限',
    limitRetention: '邮件保留',
    limitRetentionHint: '到期删除',
    days: '{n} 天',
    planFootnote:
      '日发送 / 存储是主账号总额，可在邮箱管理中分配到各邮箱；单附件大小与保留天数按账号统一生效。',
    removeAvatarTitle: '移除头像',
    removeAvatarDesc: '确定移除当前头像？侧栏将改回字母占位。',
    avatarClickTitle: '点击更换头像（居中裁成正方形，与侧栏圆形一致）',
  },
  claim: {
    title: '领取 API Key',
    desc: '领取链接只能使用一次。请复制密钥交给你的 Agent 并妥善保管。刷新本标签页可能仍会显示密钥，关闭标签后即不可再通过此链接查看。',
    claiming: '正在领取…',
    claimFailed: '领取失败',
    errUsed: '该领取链接已被使用。',
    errExpired: '该领取链接已过期。',
    errNotFound: '找不到该领取链接。',
    linkHint: '链接可能已使用或过期。可登录控制台，在邮箱管理中「更换密钥」。',
    goLogin: '去登录',
    inbox: '邮箱',
    baseUrl: 'Base URL',
    apiKey: 'API Key',
    copyKey: '复制 API Key',
    copyFailed: '无法自动复制——上方密钥已选中，请手动复制。',
    successNote: '请立即复制此 API Key 交给你的 Agent，并妥善保管。',
    loginConsole: '登录控制台',
  },
  crop: {
    title: '裁剪头像',
    hint: '拖动调整位置，滚轮或滑条缩放',
    close: '关闭',
    zoomOut: '缩小',
    zoomIn: '放大',
    zoom: '缩放',
    rotate: '旋转',
    reset: '重置',
    saveAvatar: '保存头像',
    cropFailed: '裁剪失败',
  },
  empty: {
    retry: '重试',
  },
}

export const consoleCopy: Record<Lang, ConsoleCopy> = { en, zh }

export function useConsoleCopy(): ConsoleCopy {
  const { lang } = useLang()
  return consoleCopy[lang]
}

export function fill(
  template: string,
  vars: Record<string, string | number>,
): string {
  return template.replace(/\{(\w+)\}/g, (_, key: string) =>
    vars[key] != null ? String(vars[key]) : `{${key}}`,
  )
}
