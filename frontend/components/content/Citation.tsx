'use client';

import { useState } from 'react';

interface CitationProps {
  children: string;
}

export default function Citation({ children }: CitationProps) {
  const [isHovered, setIsHovered] = useState(false);
  
  // Parse citation format: [SOURCE:<document_name>:<page_or_slide>]
  const parseCitation = (text: string) => {
    const match = text.match(/\[SOURCE:([^:]+):([^:]+)\]/);
    if (match) {
      return {
        document: match[1].trim(),
        page: match[2].trim()
      };
    }
    return { document: text, page: null };
  };

  const citation = parseCitation(children);

  return (
    <span 
      className="relative inline-block"
      onMouseEnter={() => setIsHovered(true)}
      onMouseLeave={() => setIsHovered(false)}
    >
      <button 
        className="inline-flex items-center gap-1 px-2 py-1 text-xs font-medium text-gray-600 bg-gray-100 border border-gray-300 rounded-md hover:bg-gray-200 transition-colors cursor-default"
      >
        <svg className="w-3 h-3" fill="currentColor" viewBox="0 0 20 20">
          <path fillRule="evenodd" d="M4 4a2 2 0 012-2h4.586A2 2 0 0112 2.586L15.414 6A2 2 0 0116 7.414V16a2 2 0 01-2 2H6a2 2 0 01-2-2V4z" clipRule="evenodd" />
        </svg>
        {citation.page || 'Source'}
      </button>
      
      {isHovered && (
        <div className="absolute bottom-full left-1/2 transform -translate-x-1/2 mb-2 px-3 py-2 bg-gray-900 text-white text-sm rounded-lg shadow-lg z-10 whitespace-nowrap">
          <div className="font-medium">{citation.document}</div>
          {citation.page && (
            <div className="text-gray-300 text-xs">{citation.page}</div>
          )}
          {/* Arrow pointing down */}
          <div className="absolute top-full left-1/2 transform -translate-x-1/2 w-0 h-0 border-l-4 border-r-4 border-t-4 border-transparent border-t-gray-900"></div>
        </div>
      )}
    </span>
  );
}