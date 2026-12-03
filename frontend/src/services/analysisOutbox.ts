import type { AnalysisResult } from '@/services/analysisPipeline'
import { apiClient, errorFromResponse } from '@/api/client'

export type PendingAnalysisResult = {
  id: string
  userId: string
  documentId: string
  result: AnalysisResult
  savedAt: string
}

const DATABASE_NAME = 'risk-app-analysis-outbox'
const DATABASE_VERSION = 2
const STORE_NAME = 'pending-results'
const PACKAGE_STORE_NAME = 'offline-packages'

function openDatabase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DATABASE_NAME, DATABASE_VERSION)

    request.onupgradeneeded = () => {
      const database = request.result
      if (!database.objectStoreNames.contains(STORE_NAME)) {
        database.createObjectStore(STORE_NAME, { keyPath: 'id' })
      }
      if (!database.objectStoreNames.contains(PACKAGE_STORE_NAME)) {
        database.createObjectStore(PACKAGE_STORE_NAME, { keyPath: 'id' })
      }
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error ?? new Error('Could not open the local result queue.'))
  })
}

function finishTransaction(transaction: IDBTransaction): Promise<void> {
  return new Promise((resolve, reject) => {
    transaction.oncomplete = () => resolve()
    transaction.onerror = () => reject(transaction.error ?? new Error('The local result queue failed.'))
    transaction.onabort = () => reject(transaction.error ?? new Error('The local result queue was aborted.'))
  })
}

function readRequest<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error ?? new Error('Could not read the local result queue.'))
  })
}

function resultId(userId: string, documentId: string): string {
  return `${userId}:${documentId}`
}

export type OfflineAnalysisPackage = {
  id: string
  userId: string
  documentId: string
  pdf: Blob
  template: {
    templateId: string
    version: number
    instruction: string
    schema: Record<string, unknown>
  }
  model: {
    key: string
    contextWindow: number
    temperature: number
    overlapPages: number
  }
  savedAt: string
}

export async function saveOfflinePackage(
  userId: string,
  documentId: string,
  pdf: Blob,
  template: OfflineAnalysisPackage['template'],
  model: OfflineAnalysisPackage['model'],
): Promise<void> {
  const database = await openDatabase()
  try {
    const transaction = database.transaction(PACKAGE_STORE_NAME, 'readwrite')
    transaction.objectStore(PACKAGE_STORE_NAME).put({
      id: resultId(userId, documentId),
      userId,
      documentId,
      pdf,
      template,
      model,
      savedAt: new Date().toISOString(),
    } satisfies OfflineAnalysisPackage)
    await finishTransaction(transaction)
  } finally {
    database.close()
  }
}

export async function getOfflinePackage(
  userId: string,
  documentId: string,
): Promise<OfflineAnalysisPackage | null> {
  const database = await openDatabase()
  try {
    const transaction = database.transaction(PACKAGE_STORE_NAME, 'readonly')
    const request = transaction.objectStore(PACKAGE_STORE_NAME).get(resultId(userId, documentId))
    const [packageData] = await Promise.all([readRequest(request), finishTransaction(transaction)])
    return packageData ?? null
  } finally {
    database.close()
  }
}

export async function deleteOfflinePackage(userId: string, documentId: string): Promise<void> {
  const database = await openDatabase()
  try {
    const transaction = database.transaction(PACKAGE_STORE_NAME, 'readwrite')
    transaction.objectStore(PACKAGE_STORE_NAME).delete(resultId(userId, documentId))
    await finishTransaction(transaction)
  } finally {
    database.close()
  }
}

export async function savePendingResult(
  userId: string,
  documentId: string,
  result: AnalysisResult,
): Promise<void> {
  const database = await openDatabase()
  try {
    const transaction = database.transaction(STORE_NAME, 'readwrite')
    transaction.objectStore(STORE_NAME).put({
      id: resultId(userId, documentId),
      userId,
      documentId,
      result,
      savedAt: new Date().toISOString(),
    } satisfies PendingAnalysisResult)
    await finishTransaction(transaction)
  } finally {
    database.close()
  }
}

export async function getPendingResult(
  userId: string,
  documentId: string,
): Promise<PendingAnalysisResult | null> {
  const database = await openDatabase()
  try {
    const transaction = database.transaction(STORE_NAME, 'readonly')
    const request = transaction.objectStore(STORE_NAME).get(resultId(userId, documentId))
    const [result] = await Promise.all([readRequest(request), finishTransaction(transaction)])
    return result ?? null
  } finally {
    database.close()
  }
}

export async function listPendingResults(userId: string): Promise<PendingAnalysisResult[]> {
  const database = await openDatabase()
  try {
    const transaction = database.transaction(STORE_NAME, 'readonly')
    const request = transaction.objectStore(STORE_NAME).getAll()
    const [results] = await Promise.all([readRequest(request), finishTransaction(transaction)])
    return results.filter((result) => result.userId === userId)
  } finally {
    database.close()
  }
}

export async function deletePendingResult(userId: string, documentId: string): Promise<void> {
  const database = await openDatabase()
  try {
    const transaction = database.transaction(STORE_NAME, 'readwrite')
    transaction.objectStore(STORE_NAME).delete(resultId(userId, documentId))
    await finishTransaction(transaction)
  } finally {
    database.close()
  }
}

const activeSyncs = new Map<string, Promise<void>>()

export function syncPendingResults(userId: string): Promise<void> {
  const active = activeSyncs.get(userId)
  if (active !== undefined) return active
  const sync = syncPendingResultsForUser(userId)
    .catch(() => undefined)
    .finally(() => activeSyncs.delete(userId))
  activeSyncs.set(userId, sync)
  return sync
}

async function syncPendingResultsForUser(userId: string): Promise<void> {
  if (!navigator.onLine) return
  const pending = await listPendingResults(userId)
  for (const item of pending) {
    try {
      const response = await apiClient.POST('/api/v1/documents/{document_id}/analysis', {
        params: { path: { document_id: item.documentId } },
        body: {
          template_id: item.result.plantillaId,
          template_version: item.result.plantillaVersion,
          executive_summary: item.result.resumenEjecutivo,
          risks: item.result.risks.map(toApiRisk),
          summaries: item.result.bloques.map((block) => ({
            index: block.indice,
            startPage: block.paginaInicio,
            endPage: block.paginaFin,
            summary: block.resumen,
            risks: block.risks.map(toApiRisk),
          })),
        },
      })
      if (!response.response.ok) throw errorFromResponse(response.error, response.response.status)
      await deletePendingResult(userId, item.documentId)
      await deleteOfflinePackage(userId, item.documentId)
    } catch {
      return
    }
  }
}

function toApiRisk(risk: AnalysisResult['risks'][number]) {
  return {
    key: risk.clave,
    title: risk.titulo,
    description: risk.descripcion,
    data: risk.datos,
    evidence: { pages: risk.evidencia.paginas, quote: risk.evidencia.cita },
    confidence: risk.confidence,
  }
}
