// Shared API contract types — mirrored by shared/models.py on the host side.

export interface HostIdentity {
  hostname: string;
  platform: string;
  release: string;
  arch: string;
  cpuModel: string;
  cores: number;
  localIps: string[];
  version: string;
  agentStatus: "OFFLINE" | "ONLINE";
  vaultRoot: string;
}

export interface DiskInfo {
  mount: string;
  fs: string;
  total: number;
  used: number;
  available: number;
  percent: number;
}

export interface NetInfo {
  iface: string;
  rxBytes: number;
  txBytes: number;
  rxRate: number;
  txRate: number;
}

export interface MetricsSnapshot {
  ts: number;
  host: HostIdentity;
  cpu: {
    percent: number;
    perCore: number[];
    cores: number;
    model: string;
    freqMhz: number | null;
  };
  memory: {
    total: number;
    used: number;
    available: number;
    percent: number;
    swapTotal: number;
    swapUsed: number;
  } | null;
  disks: DiskInfo[] | null;
  network: NetInfo[] | null;
  gpu: string | null;
  battery: { percent: number; state: string } | null;
  uptimeSec: number;
}

export interface ProcessRow {
  pid: number;
  ppid: number;
  user: string;
  stat: string;
  cpu: number;
  mem: number;
  etime: string;
  name: string;
  args: string;
  killable: boolean;
}

export interface FileEntry {
  name: string;
  kind: "dir" | "file";
  size: number;
  mtime: string;
  ext: string;
}

export interface FileSearchResult {
  name: string;
  path: string;
  kind: "dir" | "file";
}

export type DeviceType = "WINDOWS" | "ANDROID" | "IPHONE" | "TABLET";
export type DeviceProfile = "VIEWER" | "OPERATOR" | "CONTROLLER" | "ADMIN";

export interface DeviceInfo {
  id: string;
  name: string;
  deviceType: DeviceType;
  status: "PENDING" | "APPROVED" | "REVOKED";
  profile: DeviceProfile;
  connectionStatus: "ONLINE" | "OFFLINE";
  createdAt: string;
  lastSeenAt: string | null;
  activeSessions: number;
}

export interface SessionInfo {
  id: string;
  deviceId: string;
  deviceName: string;
  deviceType: DeviceType;
  kind: "VIEW" | "CONTROL" | "FILES";
  status: "ACTIVE" | "ENDED";
  startedAt: string;
  endedAt: string | null;
}

export interface AuditEntry {
  id: string;
  category: string;
  message: string;
  severity: "INFO" | "WARN" | "CRITICAL";
  deviceId: string | null;
  actor?: string | null;
  result?: string | null;
  createdAt: string;
}

export interface PairingInfo {
  code: string;
  expiresAt: string;
  qrUrl: string;
}

export interface DevicesResponse {
  devices: DeviceInfo[];
  sessions: SessionInfo[];
  pendingCount: number;
}
