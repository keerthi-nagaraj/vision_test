export interface RedDesaturationInitResult {
	sessionId: string;
	currentEye: 'left';
	saturationStart: number;
	saturationDecrement: number;
	saturationMin: number;
	intervalDurationMs: number;
}

export interface RedDesaturationThresholdResult {
	sessionId: string;
	eye: 'left' | 'right';
	threshold: number;
	nextEye: 'right' | null;
	finished: boolean;
}

export interface RedDesaturationResult {
	sessionId: string;
	leftThreshold: number | null;
	rightThreshold: number | null;
	difference: number;
	status: 'Normal' | 'Mild Asymmetry' | 'Significant Asymmetry';
	recommendation: string;
	timestamp: string;
}