#!/usr/bin/env bash
# Creates the Azure resources for the Shopify Ops Copilot with the Azure CLI.
# Run once after `az login`. Everything goes in one resource group, so
#   az group delete -n "$RG"
# removes it all and stops any charges.
#
# Model names and versions change over time. If a deployment step fails, open the
# Foundry portal (ai.azure.com), deploy a chat model and an embedding model by hand,
# and put their deployment names in the exports at the end.
set -euo pipefail

RG=${RG:-shopify-copilot-rg}
LOCATION=${LOCATION:-uksouth}                # Azure for Students only allows some regions; list them with:
                                             #   az policy assignment list -o json | grep -i -A15 allowedLocations
SUFFIX=${SUFFIX:-$RANDOM}
# Reuse resources from an earlier run in the same group, so reruns don't make duplicates.
FOUNDRY=${FOUNDRY:-$(az cognitiveservices account list -g "$RG" --query "[0].name" -o tsv 2>/dev/null || true)}
FOUNDRY=${FOUNDRY:-shopify-foundry-$SUFFIX}   # Foundry (Azure AI Services) resource
SEARCH=${SEARCH:-$(az search service list -g "$RG" --query "[0].name" -o tsv 2>/dev/null || true)}
SEARCH=${SEARCH:-shopify-search-$SUFFIX}      # Azure AI Search service
# Models retire over time. See what your region offers with:
#   az cognitiveservices model list -l "$LOCATION" --query "[?model.format=='OpenAI'].[model.name,model.version]" -o tsv | sort -u
CHAT_MODEL=${CHAT_MODEL:-gpt-4.1-mini}
CHAT_VERSION=${CHAT_VERSION:-2025-04-14}
EMBED_MODEL=${EMBED_MODEL:-text-embedding-3-small}
EMBED_VERSION=${EMBED_VERSION:-1}
EMBED_SKU=${EMBED_SKU:-GlobalStandard}             # "Standard" in regions that offer it

# New subscriptions must switch on each service type first (takes a minute or two).
for ns in Microsoft.CognitiveServices Microsoft.Search; do
  az provider register --namespace "$ns" --wait -o none
done

az group create -n "$RG" -l "$LOCATION" -o none

# Foundry resource that hosts the Azure OpenAI models.
az cognitiveservices account show -n "$FOUNDRY" -g "$RG" -o none 2>/dev/null || \
az cognitiveservices account create -n "$FOUNDRY" -g "$RG" -l "$LOCATION" \
  --kind AIServices --sku S0 --custom-domain "$FOUNDRY" --yes -o none

az cognitiveservices account deployment show -n "$FOUNDRY" -g "$RG" --deployment-name "$CHAT_MODEL" -o none 2>/dev/null || \
az cognitiveservices account deployment create -n "$FOUNDRY" -g "$RG" \
  --deployment-name "$CHAT_MODEL" --model-name "$CHAT_MODEL" --model-version "$CHAT_VERSION" \
  --model-format OpenAI --sku-name GlobalStandard --sku-capacity 10 -o none

az cognitiveservices account deployment show -n "$FOUNDRY" -g "$RG" --deployment-name "$EMBED_MODEL" -o none 2>/dev/null || \
az cognitiveservices account deployment create -n "$FOUNDRY" -g "$RG" \
  --deployment-name "$EMBED_MODEL" --model-name "$EMBED_MODEL" --model-version "$EMBED_VERSION" \
  --model-format OpenAI --sku-name "$EMBED_SKU" --sku-capacity 10 -o none

# Free tier of Azure AI Search supports keyword and vector (hybrid) search.
az search service show -n "$SEARCH" -g "$RG" -o none 2>/dev/null || \
az search service create -n "$SEARCH" -g "$RG" -l "$LOCATION" --sku free -o none

# Let your own login call the models (no API keys in code).
ME=$(az ad signed-in-user show --query id -o tsv)
FOUNDRY_ID=$(az cognitiveservices account show -n "$FOUNDRY" -g "$RG" --query id -o tsv)
az role assignment create --assignee "$ME" --role "Cognitive Services OpenAI User" --scope "$FOUNDRY_ID" -o none || true  # already assigned on a rerun

SEARCH_KEY=$(az search admin-key show --service-name "$SEARCH" -g "$RG" --query primaryKey -o tsv)

cat <<OUT

Done. Paste these into your terminal (or a .env file that you never commit):

export AZURE_OPENAI_ENDPOINT=https://$FOUNDRY.openai.azure.com/
export AZURE_OPENAI_CHAT_DEPLOYMENT=$CHAT_MODEL
export AZURE_OPENAI_EMBED_DEPLOYMENT=$EMBED_MODEL
export AZURE_SEARCH_ENDPOINT=https://$SEARCH.search.windows.net
export AZURE_SEARCH_INDEX=shopify-knowledge
export AZURE_SEARCH_KEY=$SEARCH_KEY

Role assignments can take a few minutes to apply.
OUT
