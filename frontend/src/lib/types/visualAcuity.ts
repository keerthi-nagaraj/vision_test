export interface SizeGroupStats {
	total: number;
	correct: number;
	incorrect: number;
	accuracy: number;
}

export interface TestResult {
	sessionId: string;
	totalQuestions: number;
	correctAnswers: number;
	incorrectAnswers: number;
	overallAccuracy: number;
	large: SizeGroupStats;
	medium: SizeGroupStats;
	small: SizeGroupStats;
	averageResponseTime: number;
	visionCategory: string;
	recommendations: string[];
	timestamp?: string;
}

export interface CurrentTarget {
	display: string;
	size: number;
	sizeGroup: 'large' | 'medium' | 'small';
	shownAt: number;
}

export interface InitSessionResult {
	sessionId: string;
	totalQuestions: number;
	questionTimerDurationMs: number;
}

export interface QuestionResult {
	questionNumber: number;
	display: string;
	size: number;
	sizeGroup: 'large' | 'medium' | 'small';
	category: string;
	shownAt: number;
	finished?: boolean;
	message?: string;
	error?: string;
}

export interface SubmitAnswerResult {
	correct: boolean;
	questionsAnswered: number;
	questionsRemaining: number;
	finished: boolean;
	error?: string;
}
