'use client';

import { useState, useRef } from 'react';

interface FileUploadProps {
  selectedFiles: File[];
  userInstructions: string;
  onFileUpload: (files: File[]) => void;
  onUserInstructionsChange: (instructions: string) => void;
  onGenerateClick: () => void;
  onFileRemove: (index: number) => void;
  isLoading: boolean;
}

export default function FileUpload({ 
  selectedFiles, 
  userInstructions,
  onFileUpload, 
  onUserInstructionsChange,
  onGenerateClick,
  onFileRemove,
  isLoading 
}: FileUploadProps) {
  const [instructionFocus, setInstructionFocus] = useState(false);
  const [isDragOver, setIsDragOver] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleDragOver = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragOver(true);
  };

  const handleDragLeave = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragOver(false);
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragOver(false);
    
    const files = Array.from(e.dataTransfer.files);
    const pdfFiles = files.filter(file => file.type === 'application/pdf');
    
    if (pdfFiles.length > 0) {
      onFileUpload(pdfFiles);
    }
  };
  
  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      const files = Array.from(e.target.files);
      const pdfFiles = files.filter(file => file.type === 'application/pdf');
      if (pdfFiles.length > 0) {
        onFileUpload(pdfFiles);
      }
      // Clear the input value to allow re-uploading the same file
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
    }
  };

  return (
    <div className="flex flex-col gap-6">
      {/* File Upload Area */}
      <div 
        className={`border-2 border-dashed rounded-lg p-8 text-center transition-colors ${
          isDragOver 
            ? 'border-blue-500 bg-blue-50' 
            : 'border-gray-300 hover:border-blue-400'
        }`}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
      >
        <input
          ref={fileInputRef}
          type="file"
          onChange={handleFileChange}
          accept="application/pdf"
          multiple
          className="hidden"
          id="file-upload"
        />
        <label htmlFor="file-upload" className="cursor-pointer">
          <svg className={`w-12 h-12 mx-auto mb-4 ${isDragOver ? 'text-blue-500' : 'text-gray-400'}`} fill="currentColor" viewBox="0 0 20 20">
            <path fillRule="evenodd" d="M3 17a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm3.293-7.707a1 1 0 011.414 0L9 10.586V3a1 1 0 112 0v7.586l1.293-1.293a1 1 0 111.414 1.414l-3 3a1 1 0 01-1.414 0l-3-3a1 1 0 010-1.414z" clipRule="evenodd" />
          </svg>
          <p className={`text-lg font-medium mb-2 ${isDragOver ? 'text-blue-700' : 'text-gray-700'}`}>
            {isDragOver
              ? 'Drop PDF files here'
              : selectedFiles && selectedFiles.length > 0 
              ? `${selectedFiles.length} file(s) selected`
              : 'Click to select PDF files'
            }
          </p>
          <p className={`${isDragOver ? 'text-blue-600' : 'text-gray-500'}`}>
            {isDragOver ? 'Release to upload' : 'or drag and drop'}
          </p>
        </label>
      </div>
      
      {/* Selected Files List */}
      {selectedFiles && selectedFiles.length > 0 && (
        <div className="space-y-3">
          <h3 className="text-lg font-medium text-gray-900">Selected Files</h3>
          <div className="space-y-2">
            {selectedFiles.map((file, index) => (
              <div
                key={`${file.name}-${index}`}
                className="flex items-center justify-between p-3 bg-gray-50 border border-gray-200 rounded-lg"
              >
                <div className="flex items-center flex-grow">
                  <div className="flex items-center mr-3">
                    <span className="bg-blue-600 text-white text-sm font-medium px-2 py-1 rounded-full min-w-[24px] text-center">
                      {index + 1}
                    </span>
                  </div>
                  <div className="flex-grow">
                    <p className="text-sm font-medium text-gray-900 truncate">
                      {file.name}
                    </p>
                    <p className="text-xs text-gray-500">
                      {(file.size / 1024 / 1024).toFixed(1)} MB
                    </p>
                  </div>
                </div>
                <button
                  onClick={() => onFileRemove(index)}
                  className="flex items-center justify-center w-8 h-8 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded-full transition-colors"
                  title="Remove file"
                >
                  <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z" clipRule="evenodd" />
                  </svg>
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
      
      {/* User Instructions */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-lg font-medium text-gray-900">Learning Preferences</h3>
          <span className="text-sm text-gray-500">Optional</span>
        </div>
        
        <div className={`relative transition-all duration-200 ${
          instructionFocus ? 'ring-2 ring-blue-500 ring-opacity-50' : ''
        }`}>
          <textarea
            value={userInstructions}
            onChange={(e) => onUserInstructionsChange(e.target.value)}
            onFocus={() => setInstructionFocus(true)}
            onBlur={() => setInstructionFocus(false)}
            placeholder={`Describe how you'd like to learn from these materials...

Examples:
• Focus heavily on lecture slides for practical examples, use textbook for background theory
• I prefer visual diagrams and step-by-step breakdowns over dense text
• Emphasize homework problems and worked solutions over conceptual explanations
• Create more content from Chapter 5-8, less from earlier chapters`}
            className="w-full h-32 p-4 border border-gray-300 rounded-lg resize-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-all duration-200"
            maxLength={2000}
          />
          <div className="absolute bottom-2 right-2 text-xs text-gray-400">
            {userInstructions.length}/2000
          </div>
        </div>
        
        {/* Helpful Tips */}
        <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
          <div className="flex items-start">
            <svg className="w-5 h-5 text-blue-600 mr-2 mt-0.5 flex-shrink-0" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z" clipRule="evenodd" />
            </svg>
            <div className="text-sm text-blue-800">
              <p className="font-medium mb-1">💡 Tip: Be specific about your learning goals</p>
              <ul className="text-blue-700 space-y-1">
                <li>• Mention which document types you prefer (slides, textbooks, notes)</li>
                <li>• Specify learning style preferences (visual, practical, theoretical)</li>
                <li>• Highlight important topics or chapters to emphasize</li>
              </ul>
            </div>
          </div>
        </div>
      </div>
      
      {/* Generate Button */}
      <button
        onClick={onGenerateClick}
        disabled={isLoading || !selectedFiles || selectedFiles.length === 0}
        className="w-full bg-blue-600 hover:bg-blue-700 text-white font-semibold py-4 px-6 rounded-lg disabled:bg-gray-300 disabled:text-gray-500 transition-all duration-200 shadow-sm"
      >
        {isLoading ? (
          <div className="flex items-center justify-center gap-2">
            <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white"></div>
            Generating Course...
          </div>
        ) : (
          'Generate Interactive Course'
        )}
      </button>
    </div>
  );
}