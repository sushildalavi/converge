package streams

import (
	"context"
	"strings"

	"github.com/redis/go-redis/v9"
)

// EnsureConsumerGroup creates the stream and consumer group, tolerating a group that already exists.
func EnsureConsumerGroup(ctx context.Context, rdb *redis.Client, streamName, groupName string) error {
	err := rdb.XGroupCreateMkStream(ctx, streamName, groupName, "0").Err()
	if err == nil {
		return nil
	}
	if strings.Contains(err.Error(), "BUSYGROUP") {
		return nil
	}
	return err
}
