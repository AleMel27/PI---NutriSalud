export type IconName =
  | 'activity'
  | 'arrow'
  | 'bell'
  | 'chart'
  | 'check'
  | 'chevron'
  | 'clipboard'
  | 'download'
  | 'filter'
  | 'heart'
  | 'home'
  | 'mail'
  | 'plus'
  | 'ruler'
  | 'search'
  | 'team'
  | 'user';

export type AvatarColor = 'blue' | 'orange' | 'purple' | 'green' | 'pink';

export type HealthStatus = 'Saludable' | 'Seguimiento' | 'Prioritario';

export type EvaluationType = 'imc' | 'jump';

export interface Worker {
  id: string;
  name: string;
  initials: string;
  email: string;
  company: string;
  role: string;
  imc: number;
  jump: number;
  status: HealthStatus;
  date: string;
  color: AvatarColor;
}

export interface EvaluationRecord {
  id: string;
  workerId: string;
  workerName: string;
  type: EvaluationType;
  value: number;
  classification: string;
  notes: string;
  notified: boolean;
  date: string;
}

export interface MonthlyStat {
  month: string;
  imc: number;
  jump: number;
}

export interface ReportCardItem {
  id: string;
  title: string;
  text: string;
  icon: IconName;
  tone: 'blue' | 'orange' | 'purple';
  meta: string;
}

export interface CompanyCoverage {
  name: string;
  progress: number;
  countLabel: string;
}

export interface NavItem {
  path: string;
  label: string;
  icon: IconName;
  showBadge?: boolean;
}
