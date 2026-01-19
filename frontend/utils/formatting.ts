export function formatDate(dateString: string): string {
  return new Date(dateString).toLocaleDateString('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  });
}

export function formatRelativeTime(dateString: string): string {
  const date = new Date(dateString);
  const now = new Date();
  const diffInSeconds = Math.floor((now.getTime() - date.getTime()) / 1000);

  if (diffInSeconds < 60) {
    return 'Just now';
  } else if (diffInSeconds < 3600) {
    const minutes = Math.floor(diffInSeconds / 60);
    return `${minutes} minute${minutes !== 1 ? 's' : ''} ago`;
  } else if (diffInSeconds < 86400) {
    const hours = Math.floor(diffInSeconds / 3600);
    return `${hours} hour${hours !== 1 ? 's' : ''} ago`;
  } else if (diffInSeconds < 604800) {
    const days = Math.floor(diffInSeconds / 86400);
    return `${days} day${days !== 1 ? 's' : ''} ago`;
  } else {
    return formatDate(dateString);
  }
}

export function formatCompetencyScore(score: number): string {
  return `${Math.round(score)}%`;
}

export function getCompetencyLevel(score: number): {
  level: string;
  color: string;
  description: string;
} {
  if (score >= 90) {
    return {
      level: 'Excellent',
      color: 'text-green-600',
      description: 'Outstanding mastery of the material'
    };
  } else if (score >= 80) {
    return {
      level: 'Good',
      color: 'text-green-500',
      description: 'Good understanding with minor gaps'
    };
  } else if (score >= 70) {
    return {
      level: 'Satisfactory',
      color: 'text-yellow-600',
      description: 'Adequate understanding, some review needed'
    };
  } else if (score >= 60) {
    return {
      level: 'Needs Improvement',
      color: 'text-orange-600',
      description: 'Basic understanding, significant review needed'
    };
  } else {
    return {
      level: 'Needs Review',
      color: 'text-red-600',
      description: 'Limited understanding, comprehensive review required'
    };
  }
}

export function truncateText(text: string, maxLength: number): string {
  if (text.length <= maxLength) return text;
  return text.slice(0, maxLength).trim() + '...';
}