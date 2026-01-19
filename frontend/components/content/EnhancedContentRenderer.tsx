'use client';

import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import Citation from './Citation';

// Enhanced Content Renderer Component
interface EnhancedContentRendererProps {
  content: string;
  contentType?: string;
  enhancements?: Array<{
    type: string;
    description: string;
  }>;
}

export default function EnhancedContentRenderer({ content, contentType, enhancements }: EnhancedContentRendererProps) {
  // Content type specific styling and enhancements
  const getContentTypeStyles = (type?: string) => {
    switch (type) {
      case 'Worked Example':
        return {
          containerClass: 'bg-green-50 border-l-4 border-green-500 rounded-r-lg',
          iconClass: 'text-green-600',
          iconSvg: (
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
              <path d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
            </svg>
          )
        };
      case 'Case Study Analysis':
        return {
          containerClass: 'bg-purple-50 border-l-4 border-purple-500 rounded-r-lg',
          iconClass: 'text-purple-600',
          iconSvg: (
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
              <path d="M3 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z"/>
            </svg>
          )
        };
      case 'Interactive Simulation':
        return {
          containerClass: 'bg-blue-50 border-l-4 border-blue-500 rounded-r-lg',
          iconClass: 'text-blue-600',
          iconSvg: (
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M11.49 3.17c-.38-1.56-2.6-1.56-2.98 0a1.532 1.532 0 01-2.286.948c-1.372-.836-2.942.734-2.106 2.106.54.886.061 2.042-.947 2.287-1.561.379-1.561 2.6 0 2.978a1.532 1.532 0 01.947 2.287c-.836 1.372.734 2.942 2.106 2.106a1.532 1.532 0 012.287.947c.379 1.561 2.6 1.561 2.978 0a1.533 1.533 0 012.287-.947c1.372.836 2.942-.734 2.106-2.106a1.533 1.533 0 01.947-2.287c1.561-.379 1.561-2.6 0-2.978a1.532 1.532 0 01-.947-2.287c.836-1.372-.734-2.942-2.106-2.106a1.532 1.532 0 01-2.287-.947zM10 13a3 3 0 100-6 3 3 0 000 6z" clipRule="evenodd"/>
            </svg>
          )
        };
      case 'Practical Workshop':
        return {
          containerClass: 'bg-orange-50 border-l-4 border-orange-500 rounded-r-lg',
          iconClass: 'text-orange-600',
          iconSvg: (
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M6 2a2 2 0 00-2 2v12a2 2 0 002 2h8a2 2 0 002-2V4a2 2 0 00-2-2H6zm1 2a1 1 0 000 2h6a1 1 0 100-2H7zm6 7a1 1 0 011 1v3a1 1 0 11-2 0v-3a1 1 0 011-1zm-3 3a1 1 0 100 2h.01a1 1 0 100-2H10zm-4 1a1 1 0 011-1h.01a1 1 0 110 2H7a1 1 0 01-1-1zm1-4a1 1 0 100 2h.01a1 1 0 100-2H7zm2 1a1 1 0 011-1h.01a1 1 0 110 2H10a1 1 0 01-1-1zm4-4a1 1 0 100 2h.01a1 1 0 100-2H13zM9 9a1 1 0 011-1h.01a1 1 0 110 2H10a1 1 0 01-1-1zM7 8a1 1 0 000 2h.01a1 1 0 000-2H7z" clipRule="evenodd"/>
            </svg>
          )
        };
      case 'Historical Context':
        return {
          containerClass: 'bg-amber-50 border-l-4 border-amber-500 rounded-r-lg',
          iconClass: 'text-amber-600',
          iconSvg: (
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm1-12a1 1 0 10-2 0v4a1 1 0 00.293.707l2.828 2.829a1 1 0 101.415-1.415L11 9.586V6z" clipRule="evenodd"/>
            </svg>
          )
        };
      case 'Comparative Analysis':
        return {
          containerClass: 'bg-teal-50 border-l-4 border-teal-500 rounded-r-lg',
          iconClass: 'text-teal-600',
          iconSvg: (
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M3 3a1 1 0 000 2v8a2 2 0 002 2h2.586l-1.293 1.293a1 1 0 101.414 1.414L10 15.414l2.293 2.293a1 1 0 001.414-1.414L12.414 15H15a2 2 0 002-2V5a1 1 0 100-2H3zm11.707 4.707a1 1 0 00-1.414-1.414L10 9.586 8.707 8.293a1 1 0 00-1.414 0l-2 2a1 1 0 101.414 1.414L8 10.414l1.293 1.293a1 1 0 001.414 0l4-4z" clipRule="evenodd"/>
            </svg>
          )
        };
      case 'Synthesis Integration':
        return {
          containerClass: 'bg-indigo-50 border-l-4 border-indigo-500 rounded-r-lg',
          iconClass: 'text-indigo-600',
          iconSvg: (
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M12.395 2.553a1 1 0 00-1.45-.385c-.345.23-.614.558-.822.88-.214.33-.403.713-.57 1.116-.334.804-.614 1.768-.84 2.734a31.365 31.365 0 00-.613 3.58 2.64 2.64 0 01-.945-1.067c-.328-.68-.398-1.534-.398-2.654A1 1 0 005.05 6.05 6.981 6.981 0 003 11a7 7 0 1011.95-4.95c-.592-.591-.98-.985-1.348-1.467-.363-.476-.724-1.063-1.207-2.03zM12.12 15.12A3 3 0 017 13s.879.5 2.5.5c0-1 .5-4 1.25-4.5.5 1 .786 1.293 1.371 1.879A2.99 2.99 0 0113 13a2.99 2.99 0 01-.879 2.121z" clipRule="evenodd"/>
            </svg>
          )
        };
      default:
        return {
          containerClass: 'bg-gray-50 border-l-4 border-gray-400 rounded-r-lg',
          iconClass: 'text-gray-600',
          iconSvg: (
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M4 4a2 2 0 012-2h4.586A2 2 0 0112 2.586L15.414 6A2 2 0 0116 7.414V16a2 2 0 01-2 2H6a2 2 0 01-2-2V4z" clipRule="evenodd"/>
            </svg>
          )
        };
    }
  };

  const contentStyles = getContentTypeStyles(contentType);

  const renderContentWithCitations = (content: string) => {
    // Split content by citation tags and process each part
    const parts = content.split(/(<cite>\[SOURCE:[^:]+:[^:]+\]<\/cite>)/g);
    
    return parts.map((part, index) => {
      // Check if this part is a citation
      const citationMatch = part.match(/<cite>\[SOURCE:([^:]+):([^:]+)\]<\/cite>/);
      
      if (citationMatch) {
        return (
          <Citation key={`citation-${index}`}>
            {`[SOURCE:${citationMatch[1]}:${citationMatch[2]}]`}
          </Citation>
        );
      } else {
        // Regular content - render with ReactMarkdown
        return (
          <ReactMarkdown 
            key={`content-${index}`}
            remarkPlugins={[remarkGfm]}
            components={{
              h1: ({children}) => (
                <h1 className="text-3xl font-bold text-gray-900 mb-4 mt-8 first:mt-0">
                  {children}
                </h1>
              ),
              h2: ({children}) => (
                <h2 className="text-2xl font-bold text-gray-900 mb-3 mt-6 first:mt-0">
                  {children}
                </h2>
              ),
              h3: ({children}) => (
                <h3 className="text-xl font-bold text-gray-900 mb-3 mt-6 first:mt-0">
                  {children}
                </h3>
              ),
              h4: ({children}) => (
                <h4 className="text-lg font-semibold text-gray-900 mb-2 mt-4">
                  {children}
                </h4>
              ),
              p: ({children}) => (
                <p className="mb-4 last:mb-0 leading-relaxed">
                  {children}
                </p>
              ),
              ul: ({children}) => (
                <ul className="mb-4 list-disc list-inside space-y-1">
                  {children}
                </ul>
              ),
              ol: ({children}) => (
                <ol className="mb-4 list-decimal list-inside space-y-1">
                  {children}
                </ol>
              ),
              li: ({children}) => (
                <li className="leading-relaxed">
                  {children}
                </li>
              ),
              blockquote: ({children}) => (
                <blockquote className="border-l-4 border-blue-500 pl-4 py-2 my-4 bg-blue-50 rounded-r-lg">
                  <p className="text-gray-700 italic">
                    {children}
                  </p>
                </blockquote>
              ),
              code: ({inline, className, children, ...props}: any) => {
                // Block code (wrapped in ```)
                if (!inline) {
                  return (
                    <pre className="my-4 font-mono text-sm leading-relaxed rounded-md bg-gray-900 text-gray-100 overflow-x-auto p-4">
                      <code className={`${className ?? ''} bg-transparent`} {...props}> {children} </code>
                    </pre>
                  );
                }

                // Inline code (`like this`)
                return (
                  <code className="font-mono bg-gray-100 text-red-600 rounded px-1">
                    {children}
                  </code>
                );
              },
            }}
          >
            {part}
          </ReactMarkdown>
        );
      }
    });
  };

  return (
    <div className="space-y-6">
      {/* TODO: SPECIALIZED CONTENT COMPONENTS - NEAR FUTURE IMPLEMENTATION
          Current contentType: {contentType}
          TODO: Route to specialized components based on content type:
          - CaseStudyComponent for "Case Study Analysis" 
          - WorkedExampleComponent for "Worked Example"
          - ComparativeAnalysisComponent for "Comparative Analysis"
          - etc.
          Backend will need specialized agents to generate structured data for each type.
      */}

      {/* Enhanced Content */}
      <div className="prose prose-lg max-w-none">
        <div className="text-gray-800 leading-relaxed text-base">
          {renderContentWithCitations(content)}
        </div>
      </div>

      {/* Enhancement suggestions hidden from users - available for future development */}
    </div>
  );
}