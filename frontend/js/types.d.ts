export interface CourseReason {
    code: string;
    [key: string]: unknown;
}

export interface Course {
    id: string;
    name: string;
    credits: number;
    group_id: string;
    term: number | null;
    passed: boolean;
    failed: boolean;
    failed_term?: number;
    status: string;
    offered_terms: number[];
    es: number;
    ls: number;
    slack: number;
    critical: boolean;
    unlock: number;
    reasons: CourseReason[];
}

export interface CourseEdge {
    source: string;
    target: string;
}

export interface PlanLimits {
    min_credits: number;
    max_credits: number;
    terms: number;
    terms_per_year: number;
    fast_track: boolean;
    major: string;
    offerings_source: string;
    pinned_courses: Record<string, number>;
    excluded_courses: string[];
    term_excluded_courses: Record<string, number[]>;
}

export interface PlanWarning {
    code: string;
    [key: string]: unknown;
}

export interface PlanDiagnostics {
    headline?: string;
    items?: string[];
    suggestions?: string[];
}

export interface PlannerData {
    status: string;
    case_id: string;
    case_name: string;
    cohort: number | null;
    failed_count: number;
    courses: Course[];
    edges: CourseEdge[];
    limits: PlanLimits;
    warnings: PlanWarning[];
    diagnostics: PlanDiagnostics | null;
    summary_text?: string;
    query?: string;
    stale?: boolean | string;
}