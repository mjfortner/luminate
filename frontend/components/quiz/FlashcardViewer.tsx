'use client';

import { useState } from 'react';
import { Flashcard } from '@/types/course';

interface FlashcardViewerProps {
  flashcards: Flashcard[];
}

export default function FlashcardViewer({ flashcards }: FlashcardViewerProps) {
  const [currentIndex, setCurrentIndex] = useState(0);
  const [showDefinition, setShowDefinition] = useState(false);

  if (flashcards.length === 0) {
    return (
      <div className="text-center py-8">
        <p className="text-gray-500">No flashcards available for this section.</p>
      </div>
    );
  }

  const currentCard = flashcards[currentIndex];

  const nextCard = () => {
    setCurrentIndex((prev) => (prev + 1) % flashcards.length);
    setShowDefinition(false);
  };

  const prevCard = () => {
    setCurrentIndex((prev) => (prev - 1 + flashcards.length) % flashcards.length);
    setShowDefinition(false);
  };

  const flipCard = () => {
    setShowDefinition(!showDefinition);
  };

  return (
    <div className="space-y-6">
      {/* Flashcard Header */}
      <div className="bg-purple-50 border border-purple-200 rounded-lg p-4">
        <h3 className="text-lg font-semibold text-purple-900 mb-2">
          Flashcards
        </h3>
        <p className="text-purple-700 text-sm">
          Review key terms and concepts. Click the card to flip it!
        </p>
        <div className="mt-2 text-sm text-purple-600">
          Card {currentIndex + 1} of {flashcards.length}
        </div>
      </div>

      {/* Flashcard */}
      <div className="max-w-2xl mx-auto">
        <div
          className="relative w-full min-h-64 cursor-pointer perspective-1000"
          onClick={flipCard}
        >
          <div className={`
            relative w-full transition-transform duration-500 transform-style-preserve-3d
            ${showDefinition ? 'rotate-y-180' : ''}
          `}>
            {/* Front of card (Term) */}
            <div className="w-full bg-white border-2 border-purple-200 rounded-xl shadow-lg flex items-center justify-center p-8 backface-hidden min-h-64">
              <div className="text-center max-w-full">
                <h4 className="text-2xl font-bold text-gray-900 mb-4 break-words">
                  {currentCard.term}
                </h4>
                <p className="text-sm text-gray-500">Click to see definition</p>
              </div>
            </div>

            {/* Back of card (Definition) */}
            <div className={`absolute inset-0 w-full bg-purple-600 border-2 border-purple-200 rounded-xl shadow-lg flex items-center justify-center p-8 backface-hidden rotate-y-180 min-h-64 ${showDefinition ? '' : 'hidden'}`}>
              <div className="text-center max-w-full">
                <p className="text-white text-lg leading-relaxed break-words">
                  {currentCard.definition}
                </p>
                <p className="text-purple-200 text-sm mt-4">Click to see term</p>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Navigation Controls */}
      <div className="flex justify-center items-center space-x-4">
        <button
          onClick={prevCard}
          disabled={flashcards.length <= 1}
          className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-md hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-purple-500 disabled:opacity-50 disabled:cursor-not-allowed"
        >
          ← Previous
        </button>
        
        <div className="flex space-x-1">
          {flashcards.map((_, index) => (
            <button
              key={index}
              onClick={() => {
                setCurrentIndex(index);
                setShowDefinition(false);
              }}
              className={`
                w-3 h-3 rounded-full transition-colors
                ${index === currentIndex 
                  ? 'bg-purple-600' 
                  : 'bg-gray-300 hover:bg-gray-400'
                }
              `}
            />
          ))}
        </div>

        <button
          onClick={nextCard}
          disabled={flashcards.length <= 1}
          className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-md hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-purple-500 disabled:opacity-50 disabled:cursor-not-allowed"
        >
          Next →
        </button>
      </div>

      {/* Additional Controls */}
      <div className="text-center">
        <button
          onClick={flipCard}
          className="px-6 py-2 bg-purple-600 text-white text-sm font-medium rounded-md hover:bg-purple-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-purple-500"
        >
          {showDefinition ? 'Show Term' : 'Show Definition'}
        </button>
      </div>

      <style jsx>{`
        .perspective-1000 {
          perspective: 1000px;
        }
        .transform-style-preserve-3d {
          transform-style: preserve-3d;
        }
        .backface-hidden {
          backface-visibility: hidden;
        }
        .rotate-y-180 {
          transform: rotateY(180deg);
        }
      `}</style>
    </div>
  );
}